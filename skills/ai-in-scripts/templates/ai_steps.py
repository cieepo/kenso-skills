"""ai_steps.py - ready-made judgment steps for kenso engines (from the ai-in-scripts skill).

Copy next to engine.py and import what you need:

    from ai_steps import AISteps
    ai = AISteps.from_ctx(ctx)                       # cache in state/ai_cache.json, budget from config
    labels = ai.classify(titles, ["product", "meme", "news"])
    best   = ai.pick_best(products, "most likely to sell to teens on TikTok", k=3)
    caps   = ai.write_captions(products, style="fun, 1 emoji, 2 hashtags", max_chars=150, lang="en")
    verdict = ai.rate_image("output/P1_slide_01.png", "9:16 product photo, no text, no watermark")

Rules this file enforces (see ai-in-scripts SKILL.md):
- Batching: one call per chunk of items, never one call per item.
- Caching: every answer is stored by a hash of (step, instruction, item); re-runs and
  retries never pay twice. Delete state/ai_cache.json to force fresh answers.
- Budget: at most `ai.max_calls_per_run` real calls per run (config.yaml), then
  BudgetExceeded is raised (the job fails cleanly and retries next run).
- Structured output: JSON only, validated with code; bad answers are retried once.
- Provider/model per step from config (`ai.provider`, `ai.model`, `ai.steps.<name>`).

config.yaml:
    ai:
      provider: auto            # auto | claude | openai | gemini | ollama
      model: ""                 # "" = provider default (claude: haiku)
      max_calls_per_run: 30
      chunk: 40                 # items per call for batch steps
      steps:                    # optional per-step override
        rate_image: {provider: claude, model: haiku}
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable

from kenso_kit import ai

__all__ = ["AISteps", "AICache", "BudgetExceeded", "ask_image"]


class BudgetExceeded(RuntimeError):
    """More AI calls than ai.max_calls_per_run in this run."""


# ------------------------------------------------------------------------------ cache
class AICache:
    """Tiny JSON cache: {key: answer}. Crash-safe write after every new answer."""

    def __init__(self, path: str | Path | None):
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        self.data: dict[str, Any] = {}
        if self.path and self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:
                self.data = {}

    @staticmethod
    def key(*parts: Any) -> str:
        raw = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def get(self, key: str) -> Any:
        return self.data.get(key)

    def put(self, key: str, value: Any) -> None:
        with self._lock:
            self.data[key] = value
            if self.path:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, self.path)


# ------------------------------------------------------------------------------ steps
class AISteps:
    def __init__(self, *, cache: AICache | None = None, max_calls: int = 30, provider: str = "auto",
                 model: str | None = None, chunk: int = 40, steps: dict | None = None, logger=None):
        self.cache = cache or AICache(None)
        self.max_calls = max_calls
        self.calls = 0
        self.provider = provider or "auto"
        self.model = model or None
        self.chunk = chunk
        self.steps = steps or {}
        self.log = logger

    @classmethod
    def from_ctx(cls, ctx) -> "AISteps":
        a = ctx.cfg.get("ai") or {}
        return cls(cache=AICache(ctx.root / "state" / "ai_cache.json"),
                   max_calls=int(a.get("max_calls_per_run", 30)), provider=a.get("provider", "auto"),
                   model=a.get("model") or None, chunk=int(a.get("chunk", 40)), steps=a.get("steps") or {},
                   logger=ctx.log)

    # ---- plumbing
    def _opts(self, step: str) -> dict:
        o = self.steps.get(step) or {}
        return {"provider": o.get("provider", self.provider), "model": o.get("model", self.model)}

    def _spend(self, step: str) -> None:
        if self.calls >= self.max_calls:
            raise BudgetExceeded(f"AI budget of {self.max_calls} calls per run used up (step {step}) - "
                                 f"raise ai.max_calls_per_run or run again later")
        self.calls += 1
        if self.log:
            self.log.info(f"  ai call {self.calls}/{self.max_calls}: {step}")

    def _ask_json(self, step: str, prompt: str, validate: Callable[[Any], bool]) -> Any:
        last = None
        for _ in range(2):                         # one retry on invalid structure
            self._spend(step)
            o = self._opts(step)
            answer = ai.ask_json(prompt, provider=o["provider"], model=o["model"], retries=0)
            if validate(answer):
                return answer
            last = answer
        raise ai.AIError(f"{step}: invalid AI answer after retry: {str(last)[:200]}")

    def _batched(self, step: str, instruction: str, items: list, build: Callable[[list], str],
                 validate_one: Callable[[Any], bool]) -> list:
        """Answer items in chunks; cached items are not sent again. Returns one answer per item."""
        keys = [AICache.key(step, instruction, self._opts(step), it) for it in items]
        out: list[Any] = [self.cache.get(k) for k in keys]
        todo = [i for i, v in enumerate(out) if v is None]
        for start in range(0, len(todo), self.chunk):
            idx = todo[start:start + self.chunk]
            part = [items[i] for i in idx]
            answer = self._ask_json(step, build(part),
                                    lambda a: isinstance(a, list) and len(a) == len(part) and all(map(validate_one, a)))
            for i, val in zip(idx, answer):
                out[i] = val
                self.cache.put(keys[i], val)
        return out

    @staticmethod
    def _numbered(items: list) -> str:
        return "\n".join(f"{n}. {it if isinstance(it, str) else json.dumps(it, ensure_ascii=False)}"
                         for n, it in enumerate(items, 1))

    # ---- classify
    def classify(self, items: list, labels: list[str], *, instruction: str = "") -> list[str]:
        """One label per item, always one of `labels` (validated)."""
        allowed = list(labels)

        def build(part):
            return (f"Classify each item into exactly one label from: {json.dumps(allowed)}.\n{instruction}\n\n"
                    f"Items:\n{self._numbered(part)}\n\n"
                    f"Return a JSON array of {len(part)} label strings, same order as the items.")
        return self._batched("classify", instruction + "|" + "|".join(allowed), items, build,
                             lambda v: v in allowed)

    # ---- pick best
    def pick_best(self, items: list, criteria: str, *, k: int = 1) -> list[dict]:
        """Choose the k best items. Returns [{"index": i, "item": items[i], "reason": "..."}], best first.
        Pre-filter with code first (price, stock, date) - send only real candidates (max ~60)."""
        if not items:
            return []
        k = min(k, len(items))
        key = AICache.key("pick_best", criteria, k, self._opts("pick_best"), items)
        cached = self.cache.get(key)
        if cached is None:
            prompt = (f"Pick the {k} best items for this goal: {criteria}\n\nItems:\n{self._numbered(items)}\n\n"
                      f'Return a JSON array of {k} objects {{"n": <item number>, "reason": "<max 15 words>"}}, '
                      f"best first, no duplicates.")

            def ok(a):
                if not isinstance(a, list) or len(a) != k:
                    return False
                ns = [x.get("n") if isinstance(x, dict) else None for x in a]
                return all(isinstance(n, int) and 1 <= n <= len(items) for n in ns) and len(set(ns)) == k
            cached = self._ask_json("pick_best", prompt, ok)
            self.cache.put(key, cached)
        return [{"index": x["n"] - 1, "item": items[x["n"] - 1], "reason": x.get("reason", "")} for x in cached]

    # ---- captions
    def write_captions(self, items: list, *, style: str = "", max_chars: int = 150, lang: str = "en",
                       examples: list[str] | None = None) -> list[str]:
        """One caption per item. Length is enforced with code (never trust the model on counts)."""
        ex = ("\nExamples of the wanted style:\n" + "\n".join(f"- {e}" for e in examples[:5])) if examples else ""
        instruction = f"{style}|{max_chars}|{lang}|{ex}"

        def build(part):
            return (f"Write one social media caption per item. Language: {lang}. Style: {style}. "
                    f"Each caption at most {max_chars} characters including hashtags and emojis. "
                    f"No quotes around captions.{ex}\n\nItems:\n{self._numbered(part)}\n\n"
                    f"Return a JSON array of {len(part)} strings, same order.")
        caps = self._batched("write_captions", instruction, items, build, lambda v: isinstance(v, str) and v.strip())
        return [fit_chars(c, max_chars) for c in caps]

    # ---- image rating (vision)
    def rate_image(self, image: str | Path, rubric: str, *, pass_score: int = 7) -> dict:
        """Score 1-10 against a rubric -> {"score", "ok", "problems": [...]}.
        Run cheap code checks first (size, ratio, file exists: kenso_kit.media.check_image)."""
        image = Path(image)
        digest = hashlib.sha256(image.read_bytes()).hexdigest()[:24]
        key = AICache.key("rate_image", rubric, self._opts("rate_image"), digest)
        cached = self.cache.get(key)
        if cached is None:
            prompt = (f"Rate this image against the requirements below. Requirements: {rubric}\n"
                      'Return ONLY JSON: {"score": <1-10 integer>, "problems": ["<short problem>", ...]} '
                      "(problems empty if none).")
            for attempt in range(2):
                self._spend("rate_image")
                o = self._opts("rate_image")
                try:
                    cached = ai.extract_json(ask_image(prompt, image, provider=o["provider"], model=o["model"]))
                except ai.AIError:
                    cached = None
                if isinstance(cached, dict) and isinstance(cached.get("score"), (int, float)):
                    break
                cached = None
            if cached is None:
                raise ai.AIError(f"rate_image: no valid rating for {image.name}")
            self.cache.put(key, cached)
        score = int(cached["score"])
        return {"score": score, "ok": score >= pass_score, "problems": list(cached.get("problems") or [])}


# ------------------------------------------------------------------------------ helpers
def fit_chars(text: str, limit: int) -> str:
    """Trim to `limit` characters at a word boundary, keeping trailing hashtags when possible."""
    text = " ".join(str(text).strip().strip('"').split()) if "\n" not in str(text) else str(text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",.;:-")
    return cut if cut else text[:limit]


def ask_image(prompt: str, image: str | Path, *, provider: str = "auto", model: str | None = None,
              timeout: int = 300) -> str:
    """Ask a vision-capable model about one image. Providers as in kenso_kit.ai:
    claude (CLI reads the file itself), openai (gpt-4o-mini), gemini (2.5 flash), ollama (llava)."""
    image = Path(image).resolve()
    providers = ai.available() if provider == "auto" else [provider]
    errors = []
    for p in providers:
        try:
            return _VISION[p](prompt, image, model, timeout).strip()
        except Exception as exc:
            errors.append(f"{p}: {exc}")
    raise ai.AIError("vision failed: " + (" | ".join(errors) or "no provider available"))


def _mime(p: Path) -> str:
    return {".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}.get(p.suffix.lower(), "image/jpeg")


def _v_claude(prompt: str, image: Path, model: str | None, timeout: int) -> str:
    exe = shutil.which("claude")
    if not exe:
        raise ai.AIError("claude CLI not found")
    with tempfile.TemporaryDirectory(prefix="kenso_vision_") as tmp:
        local = Path(tmp) / f"image{image.suffix.lower() or '.png'}"
        shutil.copyfile(image, local)
        cmd = [exe, "-p", "--model", model or ai.DEFAULT_CLAUDE_MODEL, "--output-format", "text",
               "--allowedTools", "Read", "--max-turns", "3"]
        full = f"Read the image file ./{local.name} (in the current folder) and answer.\n\n{prompt}"
        res = subprocess.run(cmd, input=full, capture_output=True, text=True, encoding="utf-8",
                             timeout=timeout, cwd=tmp)
    if res.returncode != 0:
        raise ai.AIError((res.stderr or res.stdout or "claude failed").strip()[:300])
    return res.stdout


def _v_openai(prompt: str, image: Path, model: str | None, timeout: int) -> str:
    import requests
    b64 = base64.b64encode(image.read_bytes()).decode()
    body = {"model": model or os.environ.get("OPENAI_VISION_MODEL", "gpt-4o-mini"),
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{_mime(image)};base64,{b64}"}}]}]}
    r = requests.post(os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1") + "/chat/completions",
                      headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}, json=body, timeout=timeout)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _v_gemini(prompt: str, image: Path, model: str | None, timeout: int) -> str:
    import requests
    m = model or os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    body = {"contents": [{"parts": [{"text": prompt}, {"inline_data": {
        "mime_type": _mime(image), "data": base64.b64encode(image.read_bytes()).decode()}}]}]}
    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                      params={"key": os.environ["GEMINI_API_KEY"]}, json=body, timeout=timeout)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _v_ollama(prompt: str, image: Path, model: str | None, timeout: int) -> str:
    import requests
    url = os.environ.get("OLLAMA_URL", "http://localhost:11434")
    r = requests.post(f"{url}/api/generate", json={
        "model": model or os.environ.get("OLLAMA_VISION_MODEL", "llava"), "prompt": prompt,
        "images": [base64.b64encode(image.read_bytes()).decode()], "stream": False}, timeout=timeout)
    r.raise_for_status()
    return r.json()["response"]


_VISION = {"claude": _v_claude, "openai": _v_openai, "gemini": _v_gemini, "ollama": _v_ollama}
