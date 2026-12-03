#!/usr/bin/env python3
"""site_map.py - learn a web page ONCE, cheaply: a compact list of the elements an
engine can use, each with a robust selector and 1-2 fallbacks. Replaces dumping HTML
into Claude's context (a 300 KB page becomes ~3-8 KB of useful lines).

    python site_map.py https://example.com
    python site_map.py https://studio.site.com/upload --profile "<engine>/state/browser-profile" \
        --wait-for '[data-e2e="profile-icon"]' --wait-minutes 10      # user logs in by hand first
    python site_map.py https://site.com/new --scope "form" --shot logs/form.png
    python site_map.py https://site.com --do "click:role=button[name=\"Create\"]" --do "wait:2" --scope "[role=dialog]"
    python site_map.py --launch-cdp                         # start a Chrome you can keep using between calls
    python site_map.py --cdp http://localhost:9222          # map the page that Chrome is showing now
    python site_map.py page.html --headless --json          # local file, machine-readable

Output, one line per element:
    12 button "Upload video" [data-e2e=upload-btn]  => [data-e2e="upload-btn"] | role=button[name="Upload video"] | button:has-text("Upload video")
The selectors after "=>" are ordered best first and checked for uniqueness on the page
("(x3)" = matches 3 elements: needs a scope or nth). Copy them straight into SEL={...}.

The browser is headful by default (so the user can log in) and uses a persistent profile:
`state/browser-profile` when run inside an engine folder, else ~/.kenso/sitemap-profile.
It never types passwords and never touches CAPTCHAs - if one shows up, solve it by hand
in the window (use --wait-for / --pause to give yourself time).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

INTERACTIVE_JS = r"""
(args) => {
  const {scope, max, includeText} = args;
  const out = [];
  const seen = new Set();

  // ---- deep query (walks open shadow roots, like Playwright's CSS engine) ----
  function deepAll(root, sel) {
    const res = [];
    const walk = (r) => {
      try { r.querySelectorAll(sel).forEach(e => res.push(e)); } catch (e) { return; }
      r.querySelectorAll('*').forEach(e => { if (e.shadowRoot) walk(e.shadowRoot); });
    };
    walk(root);
    return res;
  }
  function count(sel) { try { return deepAll(document, sel).length; } catch (e) { return 0; } }
  function inShadow(el) { return el.getRootNode() instanceof ShadowRoot; }

  const CANDIDATES = [
    'a[href]', 'button', 'input', 'select', 'textarea', 'summary', 'label', 'option',
    '[role]', '[contenteditable=""]', '[contenteditable="true"]', '[contenteditable="plaintext-only"]',
    '[tabindex]:not([tabindex="-1"])', '[onclick]', '[data-e2e]', '[data-testid]', '[data-test]',
    '[data-qa]', '[data-cy]', '[aria-label]', 'h1', 'h2', 'h3', 'img[alt]', 'video', 'canvas', 'iframe', 'dialog'
  ].join(',');
  const TEXT_TAGS = 'p,span,div,li,td,th,strong,em,small';
  const INTERACTIVE_ROLES = new Set(['button','link','textbox','searchbox','combobox','checkbox','radio','switch',
    'tab','menuitem','menuitemcheckbox','menuitemradio','option','slider','spinbutton','listbox','treeitem']);

  function visible(el) {
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    const s = getComputedStyle(el);
    if (s.visibility === 'hidden' || s.display === 'none' || parseFloat(s.opacity) === 0) return false;
    return true;
  }
  function clean(t, n) { t = (t || '').replace(/\s+/g, ' ').trim(); return t.length > n ? t.slice(0, n - 1) + '…' : t; }
  function implicitRole(el) {
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute('type') || '').toLowerCase();
    if (el.getAttribute('role')) return el.getAttribute('role').split(' ')[0];
    if (tag === 'a' && el.hasAttribute('href')) return 'link';
    if (tag === 'button' || tag === 'summary') return 'button';
    if (tag === 'select') return el.multiple ? 'listbox' : 'combobox';
    if (tag === 'textarea') return 'textbox';
    if (tag === 'option') return 'option';
    if (tag === 'img') return 'img';
    if (tag === 'dialog') return 'dialog';
    if (/^h[1-6]$/.test(tag)) return 'heading';
    if (tag === 'input') {
      if (['button','submit','reset','image'].includes(type)) return 'button';
      if (type === 'checkbox') return 'checkbox';
      if (type === 'radio') return 'radio';
      if (type === 'range') return 'slider';
      if (type === 'number') return 'spinbutton';
      if (type === 'search') return 'searchbox';
      if (type === 'file' || type === 'hidden') return '';
      return 'textbox';
    }
    if (el.isContentEditable) return 'textbox';
    return '';
  }
  function accName(el) {
    const lb = el.getAttribute('aria-labelledby');
    if (lb) {
      const t = lb.split(/\s+/).map(id => { const n = el.getRootNode().getElementById ? el.getRootNode().getElementById(id) : document.getElementById(id); return n ? n.innerText : ''; }).join(' ');
      if (clean(t, 80)) return clean(t, 80);
    }
    if (el.getAttribute('aria-label')) return clean(el.getAttribute('aria-label'), 80);
    const tag = el.tagName.toLowerCase();
    if (['input','select','textarea'].includes(tag)) {
      if (el.id) { const l = el.getRootNode().querySelector ? el.getRootNode().querySelector(`label[for="${CSS.escape(el.id)}"]`) : null; if (l) return clean(l.innerText, 80); }
      const pl = el.closest('label'); if (pl) return clean(pl.innerText, 80);
      if (['button','submit','reset'].includes((el.type || '').toLowerCase())) return clean(el.value, 80);
      return clean(el.getAttribute('placeholder') || el.getAttribute('title') || '', 80);
    }
    if (tag === 'img') return clean(el.getAttribute('alt'), 80);
    const t = clean(el.innerText || el.textContent, 80);
    return t || clean(el.getAttribute('title') || '', 80);
  }
  function q(v) { return '"' + String(v).replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '"'; }
  function stableId(id) { return id && !/\d{4,}|[:_-][a-z0-9]{6,}$|^[a-f0-9-]{16,}$|^(:r|radix-|headlessui-|mui-|react-)/i.test(id); }
  function stableClass(c) { return c && !/\d{3,}|^css-|^sc-|^jsx-|^_|__[a-z0-9]{5}|^[a-zA-Z]{1,3}[0-9][a-zA-Z0-9]{3,}$|^[a-z]{5,7}$/i.test(c) && c.length < 40; }
  function cssPath(el) {
    const parts = [];
    let n = el;
    for (let depth = 0; n && n.nodeType === 1 && depth < 4; depth++) {
      let p = n.tagName.toLowerCase();
      if (p === 'body' || p === 'html') break;
      if (n.id && stableId(n.id)) { parts.unshift('#' + CSS.escape(n.id)); break; }
      const cls = [...n.classList].filter(stableClass).slice(0, 2);
      if (cls.length) p += '.' + cls.map(c => CSS.escape(c)).join('.');
      const par = n.parentElement;
      if (par) {
        const sib = [...par.children].filter(c => c.tagName === n.tagName);
        if (sib.length > 1) p += `:nth-of-type(${sib.indexOf(n) + 1})`;
      }
      parts.unshift(p);
      n = n.parentElement;
    }
    return parts.join(' > ');
  }

  function selectors(el, role, name) {
    const tag = el.tagName.toLowerCase();
    const c = [];   // [selector, uniqueCount]
    const add = (s, n) => { if (s && !c.some(x => x[0] === s)) c.push([s, n === undefined ? count(s) : n]); };
    for (const a of ['data-e2e', 'data-testid', 'data-test', 'data-qa', 'data-cy']) {
      const v = el.getAttribute(a); if (v) add(`[${a}=${q(v)}]`);
    }
    const shortName = name && name.length <= 50 && !name.endsWith('…') ? name : '';
    if (role && shortName && role !== 'img') {
      // approximate uniqueness: same role + same name among candidates
      let n = 0; deepAll(document, CANDIDATES).forEach(e => { if (implicitRole(e) === role && accName(e) === shortName) n++; });
      add(`role=${role}[name=${q(shortName)}]`, n);
    }
    const al = el.getAttribute('aria-label'); if (al && al.length <= 60) add(`${tag}[aria-label=${q(al)}]`);
    if (el.id && stableId(el.id)) add('#' + CSS.escape(el.id));
    const nm = el.getAttribute('name'); if (nm && ['input','select','textarea','button'].includes(tag)) add(`${tag}[name=${q(nm)}]`);
    const ph = el.getAttribute('placeholder'); if (ph) add(`${tag}[placeholder=${q(ph)}]`);
    if (tag === 'input' && el.type === 'file') add('input[type="file"]' + (el.accept ? `[accept=${q(el.accept)}]` : ''));
    if (el.isContentEditable && el.getAttribute('contenteditable') !== null) add(`[contenteditable="true"]${el.getAttribute('role') ? `[role=${q(el.getAttribute('role'))}]` : ''}`);
    if (tag === 'iframe') { for (const a of ['title', 'name']) { const v = el.getAttribute(a); if (v) add(`iframe[${a}=${q(v)}]`); } }
    if (shortName && ['button','a','summary','label','option'].includes(tag) && shortName.length <= 40
        && (el.innerText || '').includes(shortName)) {
      let n = 0; deepAll(document, tag).forEach(e => { if ((e.innerText || '').includes(shortName)) n++; });
      add(`${tag}:has-text(${q(shortName)})`, n);
    }
    if (tag === 'a' && el.getAttribute('href') && !el.getAttribute('href').startsWith('javascript')) {
      const h = el.getAttribute('href'); if (h.length <= 80) add(`a[href=${q(h)}]`);
    }
    if (c.filter(x => x[1] === 1).length < 2 && !inShadow(el)) add(cssPath(el));
    c.sort((a, b) => (a[1] === 1 ? 0 : 1) - (b[1] === 1 ? 0 : 1));   // stable sort keeps preference order
    return c.slice(0, 3);
  }

  let root = document;
  let scopeEls = null;
  if (scope) {
    scopeEls = deepAll(document, scope);
    if (!scopeEls.length) return {error: 'scope selector matched nothing: ' + scope, items: []};
  }
  const pool = [];
  const roots = scopeEls ? scopeEls.slice(0, 5) : [document];
  for (const r of roots) {
    if (scopeEls && r.matches && r.matches(CANDIDATES)) pool.push(r);
    deepAll(r, CANDIDATES + (includeText ? ',' + TEXT_TAGS : '')).forEach(e => pool.push(e));
  }
  let truncated = false;
  for (const el of pool) {
    if (seen.has(el)) continue;
    seen.add(el);
    const tag = el.tagName.toLowerCase();
    const isFile = tag === 'input' && (el.type || '').toLowerCase() === 'file';
    if (tag === 'input' && (el.type || '').toLowerCase() === 'hidden') continue;
    const vis = visible(el);
    if (!vis && !isFile) continue;
    const role = implicitRole(el);
    const name = accName(el);
    const isText = includeText && el.matches(TEXT_TAGS) && !el.matches(CANDIDATES);
    if (isText) {
      // only leaf-ish text blocks with real content
      if (!name || name.length < 3 || el.children.length > 2) continue;
    }
    // skip decorative wrappers: generic role-less elements without a name or test id
    const hasId = ['data-e2e','data-testid','data-test','data-qa','data-cy'].some(a => el.hasAttribute(a));
    if (!isText && !role && !hasId && !isFile && !el.isContentEditable && !['label','video','canvas','iframe'].includes(tag) && !name) continue;
    // skip non-interactive children of an already listed interactive element (e.g. span inside button)
    const parentHit = el.parentElement && el.parentElement.closest('a[href],button,[role=button],[role=link],[role=menuitem],[role=tab],[role=option],label');
    if (parentHit && seen.has(parentHit) && !INTERACTIVE_ROLES.has(role) && !hasId && !isFile) continue;
    if (out.length >= max) { truncated = true; break; }
    const attrs = {};
    for (const a of ['data-e2e','data-testid','data-test','data-qa','data-cy','name','type','placeholder','aria-label','accept','href','aria-expanded','aria-checked','aria-selected','aria-disabled']) {
      const v = el.getAttribute(a); if (v !== null && v !== '') attrs[a] = clean(v, 60);
    }
    if (el.id) attrs.id = clean(el.id, 40);
    const flags = [];
    if (!vis) flags.push('hidden');
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') flags.push('disabled');
    if (el.isContentEditable && tag !== 'input' && tag !== 'textarea') flags.push('editor');
    if (inShadow(el)) flags.push('shadow');
    if (el.multiple) flags.push('multiple');
    if (tag === 'iframe') attrs.src = clean(el.getAttribute('src') || '(srcdoc)', 60);
    const r = el.getBoundingClientRect();
    if (r.bottom < 0 || r.top > innerHeight) flags.push('offscreen');
    out.push({tag, role, name, attrs, flags, text: isText,
              box: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)],
              selectors: selectors(el, role, name)});
  }
  return {items: out, truncated, title: document.title, url: location.href,
          scroll: [Math.round(scrollY), document.documentElement.scrollHeight, innerHeight]};
}
"""

ACTION_HELP = ("click:SEL  fill:SEL=TEXT  press:KEY  wait:SECONDS  waitfor:SEL  goto:URL  "
               "scroll:PIXELS  hover:SEL")


def default_profile() -> Path:
    here = Path.cwd()
    if (here / "config.yaml").exists():
        return here / "state" / "browser-profile"
    return Path.home() / ".kenso" / "sitemap-profile"


def to_url(target: str) -> str:
    if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) and not re.match(r"^[a-z]:[\\/]", target, re.I):
        return target
    p = Path(target)
    if p.exists():
        return p.resolve().as_uri()
    return "https://" + target


def find_chrome() -> str | None:
    cands = [shutil.which("chrome"), shutil.which("google-chrome"), shutil.which("google-chrome-stable"),
             shutil.which("chromium"), shutil.which("chromium-browser")]
    if sys.platform == "win32":
        for base in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")):
            if base:
                cands.append(str(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"))
    elif sys.platform == "darwin":
        cands.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    for c in cands:
        if c and Path(c).exists():
            return c
    return None


def launch_cdp(profile: Path, port: int, url: str | None) -> int:
    exe = find_chrome()
    if not exe:
        print("Google Chrome not found. Install Chrome or pass --chrome-path.")
        return 3
    profile.mkdir(parents=True, exist_ok=True)
    cmd = [exe, f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
           "--no-first-run", "--no-default-browser-check"]
    if url:
        cmd.append(url)
    kw = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
    if sys.platform == "win32":
        kw["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen(cmd, **kw)
    print(f"Chrome started with remote debugging on port {port}, profile {profile}")
    print(f"Next: python site_map.py --cdp http://localhost:{port}   (maps whatever page Chrome shows)")
    return 0


def run_action(page, spec: str) -> None:
    kind, _, arg = spec.partition(":")
    kind = kind.strip().lower()
    if kind == "click":
        page.locator(arg).first.click(timeout=15_000)
    elif kind == "hover":
        page.locator(arg).first.hover(timeout=15_000)
    elif kind == "fill":
        # fill:<selector>=<text>  (split at the LAST "=" so selectors like [name="x"] work)
        sel, _, text = arg.rpartition("=")
        loc = page.locator(sel).first
        loc.click(timeout=15_000)
        if loc.evaluate("e => e.isContentEditable"):
            page.keyboard.insert_text(text)
        else:
            loc.fill(text)
    elif kind == "press":
        page.keyboard.press(arg)
    elif kind == "wait":
        time.sleep(float(arg or 1))
    elif kind == "waitfor":
        page.locator(arg).first.wait_for(state="visible", timeout=60_000)
    elif kind == "goto":
        page.goto(to_url(arg), wait_until="domcontentloaded")
    elif kind == "scroll":
        page.mouse.wheel(0, float(arg or 800))
        time.sleep(0.6)
    else:
        raise SystemExit(f"unknown --do action '{kind}'. Use: {ACTION_HELP}")
    time.sleep(0.4)


def verify(frame, sel: str) -> int:
    try:
        return frame.locator(sel).count()
    except Exception:
        return -1


def map_frame(frame, scope: str | None, max_items: int, include_text: bool, check: bool) -> dict:
    data = frame.evaluate(INTERACTIVE_JS, {"scope": scope, "max": max_items, "includeText": include_text})
    if check:
        for it in data.get("items", []):
            if it["selectors"]:
                sel, n = it["selectors"][0]
                real = verify(frame, sel)
                if real >= 0 and real != n:
                    it["selectors"][0] = [sel, real]
    return data


def fmt_item(i: int, it: dict, prefix: str = "") -> str:
    name = f' "{it["name"]}"' if it["name"] else ""
    kind = it["tag"] + (f"[{','.join(it['flags'])}]" if it["flags"] else "")
    if it["role"] and it["role"] not in (it["tag"], "textbox" if it["tag"] in ("input", "textarea") else "-"):
        kind += f" role={it['role']}"
    if it.get("text"):
        kind = "text"
    keep = {k: v for k, v in it["attrs"].items() if k not in ("aria-label",) or not name}
    attrs = " ".join(f"{k}={v}" for k, v in keep.items() if k not in ("href",) or it["tag"] != "a" or len(v) < 50)
    sels = " | ".join(s + ("" if n == 1 else f" (x{n})" if n > 1 else " (x0?)") for s, n in it["selectors"])
    line = f"{prefix}{i:>3} {kind}{name}"
    if attrs:
        line += f" [{attrs}]"
    if sels and not it.get("text"):
        line += f"  => {sels}"
    return line


def _find_exe(name: str) -> str | None:
    """Opera / Opera GX / Brave / Vivaldi / a path -> executable (same logic as kenso_kit.browser)."""
    try:
        here = Path(__file__).resolve()
        sys.path.insert(0, str(here.parents[2] / "automate" / "kit"))
        from kenso_kit.browser import find_browser_executable
        return find_browser_executable(name)
    except Exception:
        return name if Path(name).exists() else None


def main() -> int:
    for stream in (sys.stdout, sys.stderr):   # Windows consoles (cp1250/cp437) choke on page text
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url", nargs="?", help="URL or local .html file (optional with --cdp: maps the current page)")
    ap.add_argument("--profile", help="persistent browser profile folder (default: engine state/browser-profile or ~/.kenso/sitemap-profile)")
    ap.add_argument("--channel", default="chrome",
                    help='browser: chrome (default) | edge | opera-gx | opera | brave | vivaldi | path to .exe | "" = bundled Chromium')
    ap.add_argument("--headless", action="store_true", help="no window (tests / public pages only)")
    ap.add_argument("--cdp", help="connect to a running Chrome, e.g. http://localhost:9222 (see --launch-cdp)")
    ap.add_argument("--launch-cdp", action="store_true", help="start Chrome with remote debugging + its own profile, then exit")
    ap.add_argument("--port", type=int, default=9222, help="port for --launch-cdp")
    ap.add_argument("--scope", help="CSS selector of the region to map (a form, a dialog, a sidebar)")
    ap.add_argument("--do", action="append", default=[], metavar="ACTION", help=f"run before mapping, repeatable: {ACTION_HELP}")
    ap.add_argument("--wait", type=float, default=1.5, help="seconds to let the page settle before mapping (default 1.5)")
    ap.add_argument("--wait-for", help="wait until this selector is visible (e.g. the avatar after the user logs in)")
    ap.add_argument("--wait-minutes", type=float, default=10, help="max minutes for --wait-for (default 10)")
    ap.add_argument("--pause", action="store_true", help="wait for Enter before mapping (user logs in / navigates by hand)")
    ap.add_argument("--max", type=int, default=150, help="max elements per frame (default 150)")
    ap.add_argument("--text", action="store_true", help="also list short visible text blocks (status messages, labels)")
    ap.add_argument("--no-frames", action="store_true", help="skip iframes")
    ap.add_argument("--no-check", action="store_true", help="skip Playwright uniqueness check of the first selector")
    ap.add_argument("--shot", help="save a screenshot (of --scope if given) to this .png path")
    ap.add_argument("--json", action="store_true", help="print JSON instead of compact lines")
    ap.add_argument("--keep-open", type=float, default=0, help="keep the window open N seconds after mapping")
    args = ap.parse_args()

    profile = Path(args.profile).expanduser() if args.profile else default_profile()
    if args.launch_cdp:
        return launch_cdp(Path(args.profile).expanduser() if args.profile else Path.home() / ".kenso" / "cdp-profile",
                          args.port, to_url(args.url) if args.url else None)
    if not args.url and not args.cdp:
        ap.error("give a URL (or --cdp to map the page an already running Chrome shows)")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright missing: pip install playwright && python -m playwright install chromium")
        return 3

    with sync_playwright() as pw:
        browser = context = None
        if args.cdp:
            browser = pw.chromium.connect_over_cdp(args.cdp)
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            pages = [p for p in context.pages if not p.url.startswith("devtools://")]
            page = pages[-1] if pages else context.new_page()
        else:
            profile.mkdir(parents=True, exist_ok=True)
            kw = dict(user_data_dir=str(profile), headless=args.headless, viewport={"width": 1400, "height": 900},
                      accept_downloads=True)
            kw["args"] = ["--no-first-run", "--no-default-browser-check"]
            context = None
            ch = (args.channel or "").strip()
            choices = []
            if ch.lower() in ("chrome", "edge", "msedge"):
                choices.append({"channel": "msedge" if ch.lower() in ("edge", "msedge") else "chrome"})
            elif ch:
                exe = _find_exe(ch)
                if exe:
                    choices.append({"executable_path": exe})
                choices.append({"channel": "chrome"})
            choices += [{"channel": "msedge"}, {}]
            for extra in choices:
                try:
                    context = pw.chromium.launch_persistent_context(**extra, **kw)
                    break
                except Exception as exc:
                    if not any(k in str(exc) for k in ("not found", "Executable doesn't exist", "distribution",
                                                        "Failed to launch")):
                        raise
            if context is None:
                raise SystemExit("no browser could be started - run: python -m playwright install chromium")
            time.sleep(1.5)
            pages = [p for p in context.pages if not p.url.startswith(("opera:", "chrome:", "edge:", "brave:"))]
            page = pages[0] if pages else context.new_page()
        if args.url:
            try:
                page.goto(to_url(args.url), wait_until="domcontentloaded", timeout=60_000)
            except Exception as exc:  # e.g. Opera aborts the very first navigation of a new profile
                if "ERR_ABORTED" not in str(exc):
                    raise
                time.sleep(2.5)
                page = context.new_page()
                page.goto(to_url(args.url), wait_until="domcontentloaded", timeout=60_000)
        if args.wait_for:
            print(f"waiting up to {args.wait_minutes:g} min for {args.wait_for} (log in / navigate in the window)...",
                  file=sys.stderr)
            page.locator(args.wait_for).first.wait_for(state="visible", timeout=args.wait_minutes * 60_000)
        if args.pause:
            input("Browser is open. Log in / navigate by hand, then press Enter here to map the page... ")
            page = context.pages[-1]
        for spec in args.do:
            run_action(page, spec)
            if len(context.pages) > 1 and context.pages[-1] is not page:
                page = context.pages[-1]    # action opened a new tab: follow it
                page.wait_for_load_state("domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=5_000)
        except Exception:
            pass
        time.sleep(args.wait)

        result = {"url": page.url, "title": page.title(), "frames": []}
        main_data = map_frame(page.main_frame, args.scope, args.max, args.text, not args.no_check)
        result["main"] = main_data
        if not args.no_frames and not args.scope:
            for n, fr in enumerate(page.frames[1:], 1):
                try:
                    if fr.is_detached():
                        continue
                    data = map_frame(fr, None, args.max, args.text, not args.no_check)
                    if data.get("items"):
                        result["frames"].append({"n": n, "url": fr.url[:100], "name": fr.name, **data})
                except Exception as exc:
                    result["frames"].append({"n": n, "url": fr.url[:100], "error": str(exc)[:120], "items": []})
        if args.shot:
            shot = Path(args.shot)
            shot.parent.mkdir(parents=True, exist_ok=True)
            if args.scope:
                page.locator(args.scope).first.screenshot(path=str(shot))
            else:
                page.screenshot(path=str(shot))
            result["shot"] = str(shot)

        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=1))
        else:
            if main_data.get("error"):
                print("ERROR:", main_data["error"])
            sy, sh, vh = main_data.get("scroll", [0, 0, 0])
            print(f"# {result['title'][:80]}\n# {result['url']}")
            print(f"# scroll {sy}/{sh}px (viewport {vh}px)" + (f"   scope: {args.scope}" if args.scope else ""))
            for i, it in enumerate(main_data.get("items", [])):
                print(fmt_item(i, it))
            if main_data.get("truncated"):
                print(f"# ... truncated at {args.max}: narrow with --scope or raise --max")
            for fr in result["frames"]:
                print(f"# iframe f{fr['n']} {fr.get('name') or ''} {fr['url']}  "
                      f"(engine: b.page.frame_locator('iframe[...]').locator(sel))" + (f" ERROR {fr['error']}" if fr.get("error") else ""))
                for i, it in enumerate(fr.get("items", [])):
                    print(fmt_item(i, it, prefix=f"f{fr['n']}:"))
            if args.shot:
                print(f"# screenshot: {args.shot}")
        if args.keep_open:
            time.sleep(args.keep_open)
        if not args.cdp:
            context.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
