#!/usr/bin/env python3
"""inspect_failure.py - read an engine failure cheaply, without dumping HTML into context.

Usage:
    python inspect_failure.py <engine-folder>                 latest logs/fail_*.txt of that engine
    python inspect_failure.py <engine-folder> --job P1042     latest failure of one job
    python inspect_failure.py path/to/fail_X_20260101_120000.txt
    python inspect_failure.py <engine> --selector 'role=button[name="Post"]'   override what to look for
    python inspect_failure.py <engine> --query "post publish"                  extra words to look for
    python inspect_failure.py <engine> --all --max 60         list interactive elements, no ranking
    python inspect_failure.py <engine> --list                 list the failure files, newest first

What it prints (compact, ~40 lines):
  1. the files of the failure (txt / png / html) and the page URL
  2. the error and the selector(s) that failed
  3. a "human needed?" check (captcha / login / verification text in the page)
  4. do the old selector's tokens still exist in the HTML?
  5. the interactive elements most similar to the failing selector, each with
     ready-to-paste selector candidates in kenso preference order
     (role+name > data-e2e/data-testid > aria-label > text > id)

Standard library only. Never prints the whole HTML.
"""
from __future__ import annotations

import argparse
import ast
import difflib
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

INTERACTIVE_TAGS = {"a", "button", "input", "select", "textarea", "summary", "label", "option"}
INTERACTIVE_ROLES = {"button", "link", "textbox", "checkbox", "radio", "tab", "menuitem", "combobox",
                     "switch", "option", "searchbox", "menuitemcheckbox", "menuitemradio"}
TEST_ATTRS = ("data-e2e", "data-testid", "data-test", "data-qa", "data-test-id", "data-cy")
SKIP_TAGS = {"script", "style", "noscript", "svg", "path", "head", "meta", "link", "template"}
VOID = {"input", "br", "img", "hr", "meta", "link", "source", "wbr", "area", "base", "col", "embed", "param", "track"}
BLOCKER_WORDS = ("captcha", "verify you are human", "i'm not a robot", "unusual activity", "unusual traffic",
                 "enter the code", "verification code", "two-factor", "2-step",
                 "temporarily blocked", "suspended", "confirm it's you", "are you a robot")
WEAK_BLOCKER_WORDS = ("log in", "sign in", "login")
IMPLICIT_ROLE = {"button": "button", "a": "link", "select": "combobox", "textarea": "textbox", "summary": "button"}
INPUT_ROLE = {"checkbox": "checkbox", "radio": "radio", "button": "button", "submit": "button",
              "search": "searchbox", "text": "textbox", "email": "textbox", "url": "textbox",
              "tel": "textbox", "password": "textbox", "number": "spinbutton"}


class Node:
    __slots__ = ("tag", "attrs", "text", "parent", "depth")

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent = tag, dict(attrs), parent
        self.text: list[str] = []
        self.depth = (parent.depth + 1) if parent else 0


class Collector(HTMLParser):
    """Collects every element (except scripts/styles) with its own text, cheaply."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.nodes: list[Node] = []
        self.stack: list[Node] = []
        self.skip = 0
        self.page_text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            if tag not in VOID:
                self.skip += 1
            return
        if self.skip:
            return
        node = Node(tag, [(k, v or "") for k, v in attrs], self.stack[-1] if self.stack else None)
        self.nodes.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        if tag in SKIP_TAGS or self.skip:
            return
        self.nodes.append(Node(tag, [(k, v or "") for k, v in attrs], self.stack[-1] if self.stack else None))

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            if self.skip and tag not in VOID:
                self.skip -= 1
            return
        if self.skip:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.skip:
            return
        t = " ".join(data.split())
        if not t:
            return
        self.page_text.append(t)
        for n in self.stack[-6:]:  # text counts for the element and its close ancestors
            n.text.append(t)


def own_text(node: Node, limit: int = 60) -> str:
    t = " ".join(node.text)
    return (t[: limit - 1] + "…") if len(t) > limit else t


def role_of(node: Node) -> str:
    if node.attrs.get("role"):
        return node.attrs["role"]
    if node.tag == "input":
        return INPUT_ROLE.get(node.attrs.get("type", "text").lower(), "textbox")
    return IMPLICIT_ROLE.get(node.tag, "")


def is_interactive(node: Node) -> bool:
    a = node.attrs
    if node.tag == "input" and a.get("type", "").lower() == "hidden":
        return False
    if node.tag in INTERACTIVE_TAGS or a.get("role", "") in INTERACTIVE_ROLES:
        return True
    if a.get("contenteditable", "").lower() in ("", "true") and "contenteditable" in a:
        return True
    if any(k in a for k in TEST_ATTRS) or "aria-label" in a or "onclick" in a or a.get("tabindex", "x") == "0":
        return True
    return False


def short_ctx(node: Node) -> str:
    """Nearest 2 meaningful ancestors, e.g. form#upload > div[data-e2e=editor]."""
    parts = []
    p = node.parent
    while p and len(parts) < 2:
        a = p.attrs
        key = next((f"[{k}={a[k]}]" for k in TEST_ATTRS if a.get(k)), "") or (f"#{a['id']}" if a.get("id") else "") \
            or (f"[role={a['role']}]" if a.get("role") else "")
        if key or p.tag in ("form", "dialog", "main", "nav", "header", "footer", "aside"):
            parts.append(p.tag + key)
        p = p.parent
    return " > ".join(reversed(parts))


def candidates(node: Node) -> list[str]:
    a, out = node.attrs, []
    name = a.get("aria-label") or own_text(node, 40) or a.get("placeholder") or a.get("title") or a.get("alt") or ""
    role = role_of(node)
    if role and name:
        out.append(f'role={role}[name="{name}"]')
    for k in TEST_ATTRS:
        if a.get(k):
            out.append(f'[{k}="{a[k]}"]')
            break
    if a.get("aria-label"):
        out.append(f'[aria-label="{a["aria-label"]}"]')
    if a.get("placeholder"):
        out.append(f'[placeholder="{a["placeholder"]}"]')
    if own_text(node, 40) and node.tag in ("button", "a", "label", "summary"):
        out.append(f'{node.tag}:has-text("{own_text(node, 40)}")')
    if a.get("name"):
        out.append(f'{node.tag}[name="{a["name"]}"]')
    if a.get("id") and not re.search(r"\d{3,}|[a-f0-9]{8,}|:r", a["id"]):
        out.append(f"#{a['id']}")
    if a.get("type") == "file":
        out.append("input[type=file]")
    seen, uniq = set(), []
    for c in out:
        if c not in seen:
            seen.add(c)
            uniq.append(c)
    return uniq[:3]


def describe(node: Node) -> str:
    a = node.attrs
    bits = [node.tag]
    if role_of(node):
        bits.append(f"role={role_of(node)}")
    for k in ("aria-label", *TEST_ATTRS, "id", "name", "type", "placeholder", "title", "href"):
        if a.get(k):
            v = a[k][:50]
            bits.append(f'{k}="{v}"')
    for k in ("disabled", "aria-disabled", "aria-hidden", "hidden"):
        if k in a:
            bits.append(f"{k}={a[k] or 'true'}")
    t = own_text(node)
    if t:
        bits.append(f'text="{t}"')
    return " ".join(bits)


# ------------------------------------------------------------------ selector tokens
def tokens_from_selector(sel: str) -> list[str]:
    toks: list[str] = []
    toks += re.findall(r"""["']([^"']{2,80})["']""", sel)                  # quoted values
    toks += re.findall(r"#([\w-]{2,})", sel)                              # ids
    toks += [c for c in re.findall(r"\.([\w-]{3,})", sel) if not re.search(r"\d{3,}", c)]
    toks += re.findall(r"text=([^\]\[>]+)", sel)
    toks += re.findall(r"has-text\(([^)]+)\)", sel)
    out, seen = [], set()
    for t in toks:
        t = t.strip().strip("\"'/")
        parts = [t] + [w for w in re.split(r"[-_\s]+", t) if len(w) >= 4 and w != t]
        for p in parts:
            if len(p) >= 2 and p.lower() not in seen:
                seen.add(p.lower())
                out.append(p)
    return out


def extract_failed_selectors(text: str) -> list[str]:
    sels: list[str] = []
    m = re.search(r"(?:selectors appeared within \d+s|still visible after \d+s): (\[.*\])", text)
    if m:
        try:
            sels += [str(x) for x in ast.literal_eval(m.group(1))]
        except (ValueError, SyntaxError):
            pass
    for m in re.finditer(r"(?:waiting for|locator\()\s*(?:get_by_\w+\()?(?:locator\()?[\"']([^\n]+?)[\"']\)?", text):
        sels.append(m.group(1))
    for m in re.finditer(r"Locator\.\w+: .*\n.*waiting for (.+)", text):
        sels.append(m.group(1).strip())
    out, seen = [], set()
    for s in sels:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out[:6]


def score(node: Node, toks: list[str]) -> float:
    if not toks:
        return 0.0
    blob_parts = [own_text(node, 80), role_of(node), node.tag] + [v for v in node.attrs.values()]
    blob = " | ".join(blob_parts).lower()
    s = 0.0
    for t in toks:
        tl = t.lower()
        if tl in blob:
            s += 3.0 + min(len(tl), 20) / 10
        else:
            best = max((difflib.SequenceMatcher(None, tl, w).ratio() for w in re.findall(r"[\w-]+", blob)), default=0)
            if best > 0.75:
                s += best * 1.5
    if any(k in node.attrs for k in TEST_ATTRS) or "aria-label" in node.attrs:
        s += 0.3
    return s


# ------------------------------------------------------------------ files
def find_failures(engine: Path, job: str | None) -> list[Path]:
    logs = engine / "logs"
    files = sorted(logs.glob("fail_*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
    if job:
        files = [f for f in files if f.name.startswith(f"fail_{job}_")]
    return files


def tail_error(text: str, n: int = 8) -> str:
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    # keep the URL line + the last n lines of the traceback (the error itself)
    url = next((ln for ln in lines if ln.startswith("URL:")), "")
    body = [ln for ln in lines if not ln.startswith("URL:")][-n:]
    return "\n".join(([url] if url else []) + [("  " + b[:300]) for b in body])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="engine folder, or a logs/fail_*.txt file")
    ap.add_argument("--job", help="only failures of this job id")
    ap.add_argument("--selector", action="append", default=[], help="selector to look for (overrides the one in the error)")
    ap.add_argument("--query", default="", help="extra words describing the element (e.g. 'post publish')")
    ap.add_argument("--max", type=int, default=12, help="how many elements to print (default 12)")
    ap.add_argument("--all", action="store_true", help="no ranking: list interactive elements in page order")
    ap.add_argument("--list", action="store_true", help="list failure files and exit")
    ap.add_argument("--region", default="", help="only elements inside an ancestor matching this text, e.g. 'dialog' or 'form'")
    args = ap.parse_args()

    target = Path(args.target).expanduser()
    if target.is_file():
        txt = target
        engine = target.parent.parent
    else:
        engine = target
        files = find_failures(engine, args.job)
        if args.list:
            for f in files[:30]:
                print(f"{f.name}   ({'png ' if f.with_suffix('.png').exists() else '    '}"
                      f"{'html' if f.with_suffix('.html').exists() else '    '})")
            if not files:
                print("no failure files in", engine / "logs")
            return 0
        if not files:
            print(f"No logs/fail_*.txt in {engine}. Nothing failed with artifacts - check logs/run_*.log "
                  f"and `python main.py status`.")
            return 1
        txt = files[0]
    png, html = txt.with_suffix(".png"), txt.with_suffix(".html")

    err = txt.read_text(encoding="utf-8", errors="replace")
    print(f"FAILURE  {txt.name}   (of {len(find_failures(engine, None))} in logs/)")
    print(f"  files: txt ok | png {'ok' if png.exists() else 'MISSING'} | html {'ok' if html.exists() else 'MISSING'}"
          + (f"  -> Read {png}" if png.exists() else ""))
    print("ERROR")
    print(tail_error(err))

    failed = args.selector or extract_failed_selectors(err)
    toks = []
    for s in failed:
        toks += tokens_from_selector(s)
    toks += [w for w in re.findall(r"[\w-]{3,}", args.query)]
    toks = list(dict.fromkeys(toks))
    print("FAILED SELECTOR(S)")
    print("  " + ("\n  ".join(failed) if failed else "(none found in the error - pass --selector or --query)"))

    if not html.exists():
        print("\nNo .html saved - cannot inspect the page. Open the .png, or reproduce with "
              "`python main.py run --dry-run --once` and read the new failure.")
        return 0

    col = Collector()
    col.feed(html.read_text(encoding="utf-8", errors="replace"))
    page_text = " ".join(col.page_text).lower()

    hits = [w for w in BLOCKER_WORDS if w in page_text]
    weak = [w for w in WEAK_BLOCKER_WORDS if w in page_text]
    if weak and not hits:
        print("\nnote (weak signal): page text mentions " + ", ".join(weak) + " - check the .png: is it a login page?")
    if hits:
        print("\nHUMAN-NEEDED? page text contains: " + ", ".join(hits[:5]))
        print("  If the .png shows a login/CAPTCHA/verification page this is NOT a selector problem: "
              "run `python main.py login`, do not edit selectors.")

    interactive = [n for n in col.nodes if is_interactive(n)]
    if args.region:
        interactive = [n for n in interactive if args.region.lower() in short_ctx(n).lower()]
    print(f"\nPAGE  {len(col.nodes)} elements, {len(interactive)} interactive")
    if toks:
        present = [t for t in toks if t.lower() in page_text or any(t.lower() in str(v).lower()
                   for n in interactive for v in n.attrs.values())]
        gone = [t for t in toks if t not in present]
        print(f"  old tokens still in page: {present or 'none'}")
        print(f"  old tokens GONE:          {gone or 'none'}")

    if args.all or not toks:
        ranked = [(0.0, n) for n in interactive][: max(args.max, 1)]
        title = "INTERACTIVE ELEMENTS (page order)"
    else:
        ranked = sorted(((score(n, toks), n) for n in interactive), key=lambda x: -x[0])
        ranked = [(s, n) for s, n in ranked if s > 0][: args.max]
        title = "MOST SIMILAR TO THE FAILING SELECTOR (best first)"
    print(title)
    if not ranked:
        print("  nothing similar. The element may be inside an iframe / shadow DOM / not rendered yet "
              "(read the .png), or the page is a different screen. Try --all --max 40.")
    for s, n in ranked:
        ctx = short_ctx(n)
        print(f"  - {describe(n)}" + (f"   [in {ctx}]" if ctx else ""))
        cands = candidates(n)
        if cands:
            print("      try: " + "  |  ".join(cands))
    print("\nNEXT: pick the best candidates, give 2-3 fallbacks, patch engine.py, then "
          "`python main.py run --dry-run --once`.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
