# engine.py patterns

All patterns plug into the template's `process(job, ctx)`. `main.py` already handles
the queue, state, retries, limits, pace, login, failure screenshots and notifications.

## 1. Browser flow (upload / post / submit)

```python
from kenso_kit import HumanNeeded, SkipJob
from kenso_kit.notify import ask_approval

NEEDS_BROWSER = True
LOGIN_URL = "https://www.example.com/upload"
LOGGED_IN = ['[data-e2e="profile-icon"]', 'img[alt*="avatar" i]']

SEL = {  # every selector also documented in AUTOMATION.md
    "file_input": ['input[type="file"]'],
    "caption":    ['div[contenteditable="true"][role="textbox"]', 'textarea[name="caption"]'],
    "post":       ['role=button[name="Post"]', '[data-e2e="post-button"]', 'button:has-text("Post")'],
    "success":    ['text=/uploaded|posted|published/i', '[data-e2e="upload-success"]'],
}

def process(job, ctx):
    b = ctx.browser
    video = job.get("path") or job["file"]
    b.goto(LOGIN_URL)
    b.upload(video, input_selectors=SEL["file_input"])
    b.wait_for(['text=/uploaded|100%/i', 'video'], timeout=300_000)   # big files take time
    b.fill(SEL["caption"], job.get("caption", ""))
    if ctx.dry_run:
        shot = b.screenshot(f"{job.id}_ready")
        ctx.log.info(f"  dry run: ready to post, see {shot.name}")
        return None
    if ctx.cfg.get("require_approval") and not ask_approval(f"Post {job.id}?", image=b.screenshot(job.id)):
        raise SkipJob("not approved")
    b.click(SEL["post"])
    b.wait_for(SEL["success"], timeout=120_000)
    return {"posted_at": __import__("datetime").datetime.now().isoformat(timespec="seconds")}
```

## 2. Pure file batch (no browser)

```python
from pathlib import Path
from kenso_kit import media

NEEDS_BROWSER = False
REQUIRES = ["PIL"]

def process(job, ctx):
    src = Path(job["path"])
    out = ctx.out / media.output_name(job.id, size=(1080, 1920), ext="jpg")
    if out.exists():
        return {"file": str(out)}           # idempotent
    media.fit_cover(src, out, 1080, 1920)
    problems = media.check_image(out, size=(1080, 1920))
    if problems:
        raise ValueError("; ".join(problems))
    return {"file": str(out)}
```

## 3. Generate -> inspect -> assemble (multi-step job)

Keep each step re-runnable and keep intermediate files in a per-job work folder:

```python
def process(job, ctx):
    work = ctx.root / "work" / f"{job.id}"
    work.mkdir(parents=True, exist_ok=True)
    parts = generate(job, ctx, work)        # e.g. images from ChatGPT; skips parts that already exist
    bad = inspect(parts, ctx)               # deterministic checks first, AI rating only if needed
    for p in bad:
        regenerate(p, ctx, work)            # targeted fix, not a full redo
    final = assemble(parts, ctx, work)      # e.g. ffmpeg slideshow / carousel export
    return {"output": str(final)}
```
Name files `<id>_<lang>_<part>_<WxH>.<ext>` so any step can resume from disk.

## 4. QA + correction loop (AI generators)

Check results with code first (size, aspect ratio, file present, text bounding boxes
from your own template). Only when a visual judgment is needed, ask a cheap vision
model or re-prompt the generator with a **narrow** correction:

```
Same picture, change only this: <one precise change>.
Keep the scene, the product, the wording, the font and the 9:16 portrait size exactly the same.
```
Cap corrections (e.g. 2 per item), then mark the job failed for a human look.
Better: avoid the loop entirely - let AI make the picture WITHOUT text, then put the
text on with code (`slide-maker`) at exact positions.

## 5. Freshness rule (prices, stock, trends)

```python
import datetime as dt
MAX_AGE_H = ctx.cfg.get_path("data.max_age_hours", 24)
fetched = dt.datetime.fromisoformat(job["fetched_at"])
if dt.datetime.now() - fetched > dt.timedelta(hours=MAX_AGE_H):
    raise SkipJob(f"data older than {MAX_AGE_H}h - refresh first")
```

## 6. Human-needed inside a flow

`b.goto()` and `b.find()` already detect CAPTCHA / verification and wait for the user.
For site-specific walls add selectors in config:
```yaml
browser:
  extra_blockers: ['text="Verify it\'s you"', '#two-factor-form']
```
Or explicitly: `b.wait_for_human("approve the login on your phone", until=lambda: b.exists(LOGGED_IN))`.

## 7. Post-publish check (one-time verification)

After posting, store the URL / id in the result. A separate tiny engine (or an
`autopilot` job an hour later) opens each URL and confirms it is live, the link works,
the caption is right - and pings on problems.

## 8. Multi-account

One engine folder per account (copy the folder, change `engine.name` and the profile
folder). Never share one browser profile between accounts or between two engines
running at the same time (`run_lock` blocks double runs per engine).

## 9. Chaining engines

Engine A writes to `output/`; engine B uses `queue.source: ../engine-a/output`.
Each stays small, testable and fixable on its own.
