# Changelog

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
