# Changelog

## 1.0.5 - 2026-12

- youtube-poster verified live up to Save (Polish "checks complete" text detected); README test table updated.

## 1.0.4 - 2026-12

- README: honest "what has been tested" table and a ChatGPT desktop app FAQ.

## 1.0.3 - 2026-12

- chatgpt-images: new default `chatgpt.mode: app` - drives the ChatGPT desktop app on Windows
  through UI Automation (`chatgpt_app.py`). Free, uses the normal ChatGPT plan, no website
  "verify you are human" check. Verified live: prompt -> image -> 1080x1920 file in ~50 s.
  Save dialogs are filled by their fixed control ids and never overwrite other files.
- youtube-poster: Polish "checks complete" text, upload progress written to the log.

## 1.0.2 - 2026-12

Live-tested on real TikTok, Instagram, YouTube and ChatGPT accounts (Polish UI, Opera GX).

- Any Chromium browser: `browser.channel: chrome | edge | opera-gx | opera | brave | vivaldi`
  or a path to the .exe, with automatic fallback to Chrome / Edge / built-in Chromium.
- `login.bat` opens the user's normal browser (not script-controlled) on the engine's
  profile, so Google / YouTube sign-in works; the engine reuses the saved session.
- Cookie banners are declined automatically (privacy-friendly choice, many languages).
- Invisible Cloudflare / reCAPTCHA frames no longer count as "needs a human".
- tiktok-poster: verified live up to Post - multilingual texts, visibility by position,
  closes the content-check / feature popups.
- instagram-poster: verified live up to Share - EN + PL selectors.
- youtube-poster: new Create button selector, PL progress / result texts (verified up to
  the file picker).
- chatgpt-images: new `chatgpt.mode: api` (official OpenAI Images API) for PCs where
  chatgpt.com keeps showing a "verify you are human" loop to the engine window.

## 1.0.1 - 2026-12

Fixes from live checks on real sites and a real double-click setup.

- Windows launchers (`run.bat`, `login.bat`, `status.bat`) call `setup.bat` by full path,
  so first-time setup also works where `NoDefaultCurrentDirectoryInExePath` is set.
- chatgpt-images: selectors updated after a live check of chatgpt.com
  (`textarea[name="prompt"]`, `form button[type="submit"]`); limit / refusal detection
  also understands the Polish UI; refused prompts fail at once instead of being retried.
- Kit: `GiveUp` (fail without retries), Polish "verify you are human" texts in blocker
  detection, rule in the conventions for translated website labels.
- browser-bot `site_map.py`: `fill:` action works with selectors containing `=`.
- Posters verified on the live sites to detect a logged-out session correctly.

## 1.0.0 - 2026-12

First public release.

- 20 skills: start, automate, find-automations, hq, autopilot, fix-bot, browser-bot,
  desktop-bot, ai-in-scripts, chatgpt-images, ai-video-bot, caption-writer, slide-maker,
  video-factory, tiktok-poster, instagram-poster, youtube-poster, trend-scout,
  data-harvester, money-recipes.
- `kenso_kit` shared Python kit: crash-safe job queue (CSV / Excel / inbox folder),
  persistent-profile browser with selector fallbacks and human-needed handling,
  human pace, notifications (Telegram / Discord / ntfy) with YES/NO approvals,
  cheap batched AI, ffmpeg/Pillow helpers. Tested with pytest.
- One-command engine scaffolder (`automate/scripts/new_engine.py`) with double-click
  `setup` / `login` / `run` / `status` scripts for Windows, macOS and Linux.
- Plugin + marketplace manifests, one-line installers, docs.
