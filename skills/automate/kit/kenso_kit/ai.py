"""Cheap AI for the few steps that truly need judgment.

Rule: batch it. One call that writes 100 captions beats 100 calls.

Providers (provider="auto" picks the first available, in this order):
    claude  - the `claude` CLI in print mode with a small model (uses your Claude plan,
              a few tokens per call). No API key needed.
    openai  - OPENAI_API_KEY   (+ OPENAI_MODEL, default gpt-4o-mini)
    gemini  - GEMINI_API_KEY   (+ GEMINI_MODEL, default gemini-2.5-flash)
    ollama  - local, free      (+ OLLAMA_MODEL, default llama3.1; OLLAMA_URL)

    from kenso_kit import ai
    text = ai.ask("Write a 1-line hook for: wireless mood lamp", max_words=20)
    rows = ai.ask_json("Return JSON list of 5 hashtags for: mood lamp")
    caps = ai.map_batch(products, "Write a TikTok caption (max 150 chars) for each product")
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from typing import Any

DEFAULT_CLAUDE_MODEL = os.environ.get("KENSO_CLAUDE_MODEL", "haiku")


class AIError(RuntimeError):
    pass


def available() -> list[str]:
    out = []
    if shutil.which("claude"):
        out.append("claude")
    if os.environ.get("OPENAI_API_KEY"):
        out.append("openai")
    if os.environ.get("GEMINI_API_KEY"):
        out.append("gemini")
    if _ollama_up():
        out.append("ollama")
    return out


def _ollama_up() -> bool:
    try:
        import requests
        url = os.environ.get("OLLAMA_URL", "http://localhost:11434")
        return requests.get(f"{url}/api/tags", timeout=1.5).ok
    except Exception:
        return False


def ask(prompt: str, *, provider: str = "auto", model: str | None = None, system: str | None = None,
        timeout: int = 300, max_words: int | None = None) -> str:
    if max_words:
        prompt += f"\n\nAnswer in at most {max_words} words. Output only the answer."
    providers = available() if provider == "auto" else [provider]
    if not providers:
        raise AIError("no AI provider available: install Claude Code (claude CLI), or set OPENAI_API_KEY / "
                      "GEMINI_API_KEY in .env, or run Ollama locally")
    errors = []
    for p in providers:
        try:
            return _CALL[p](prompt, model=model, system=system, timeout=timeout).strip()
        except Exception as exc:  # try the next provider
            errors.append(f"{p}: {exc}")
    raise AIError("all providers failed: " + " | ".join(errors))


def _claude(prompt: str, model: str | None, system: str | None, timeout: int) -> str:
    exe = shutil.which("claude")
    if not exe:
        raise AIError("claude CLI not found")
    cmd = [exe, "-p", "--model", model or DEFAULT_CLAUDE_MODEL, "--output-format", "text"]
    if system:
        cmd += ["--append-system-prompt", system]
    # empty temp dir: no project files / CLAUDE.md loaded -> fewer tokens
    with tempfile.TemporaryDirectory(prefix="kenso_ai_") as tmp:
        res = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                             timeout=timeout, cwd=tmp)
    if res.returncode != 0:
        raise AIError((res.stderr or res.stdout or "claude failed").strip()[:500])
    return res.stdout


def _openai(prompt: str, model: str | None, system: str | None, timeout: int) -> str:
    import requests
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    r = requests.post(os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1") + "/chat/completions",
                      headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                      json={"model": model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini"), "messages": msgs},
                      timeout=timeout)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _gemini(prompt: str, model: str | None, system: str | None, timeout: int) -> str:
    import requests
    m = model or os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    body: dict[str, Any] = {"contents": [{"parts": [{"text": prompt}]}]}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                      params={"key": os.environ["GEMINI_API_KEY"]}, json=body, timeout=timeout)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _ollama(prompt: str, model: str | None, system: str | None, timeout: int) -> str:
    import requests
    url = os.environ.get("OLLAMA_URL", "http://localhost:11434")
    r = requests.post(f"{url}/api/generate", json={"model": model or os.environ.get("OLLAMA_MODEL", "llama3.1"),
                                                   "prompt": prompt, "system": system or "", "stream": False},
                      timeout=timeout)
    r.raise_for_status()
    return r.json()["response"]


_CALL = {"claude": _claude, "openai": _openai, "gemini": _gemini, "ollama": _ollama}


def extract_json(text: str) -> Any:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for open_c, close_c in (("[", "]"), ("{", "}")):
        start, end = text.find(open_c), text.rfind(close_c)
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                continue
    raise AIError(f"no valid JSON in AI answer: {text[:200]}")


def ask_json(prompt: str, retries: int = 1, **kw) -> Any:
    prompt += "\n\nReturn ONLY valid JSON. No markdown, no comments, no text before or after."
    last: Exception | None = None
    for _ in range(retries + 1):
        try:
            return extract_json(ask(prompt, **kw))
        except AIError as exc:
            last = exc
    raise AIError(str(last))


def map_batch(items: list[Any], instruction: str, *, chunk: int = 40, **kw) -> list[str]:
    """Apply one instruction to many items with few calls. Returns one string per item, same order."""
    out: list[str] = []
    for i in range(0, len(items), chunk):
        part = items[i:i + chunk]
        numbered = "\n".join(f"{n}. {json.dumps(it, ensure_ascii=False) if not isinstance(it, str) else it}"
                             for n, it in enumerate(part, 1))
        prompt = (f"{instruction}\n\nItems:\n{numbered}\n\n"
                  f"Return a JSON array of exactly {len(part)} strings, one per item, in the same order.")
        result = ask_json(prompt, **kw)
        if not isinstance(result, list) or len(result) != len(part):
            raise AIError(f"expected {len(part)} results, got {len(result) if isinstance(result, list) else type(result).__name__}")
        out.extend(str(r) for r in result)
    return out
