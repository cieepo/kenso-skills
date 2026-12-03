---
name: start
description: Onboarding and router for kenso-skills. Use when the user is new, types /kenso:start, asks "what can you automate for me", "how do I use kenso", "where do I begin", "help me make money with automation", or describes a goal without knowing which kenso skill fits. Checks the computer is ready (Python, ffmpeg, Chrome), creates the ~/kenso-automations workspace, then routes the user to the right skill.
---

# start - welcome to kenso-skills

Goal: in under 3 minutes the user knows what is possible, their PC is ready, and they
are building their first engine. Talk simply. Assume zero coding knowledge.

## 1. Check the computer (one command)

```bash
python "<this skill folder>/scripts/doctor.py"
```
(Windows may need `py -3` instead of `python`.) It prints OK/missing for Python,
pip/venv, Google Chrome, ffmpeg, git and the workspace folder, with the exact
install command for anything missing. Offer to run the install commands for the user
(e.g. `winget install Gyan.FFmpeg`) and re-run the doctor. Python itself missing:
Windows `winget install Python.Python.3.12`, macOS `brew install python`.

The doctor also creates `~/kenso-automations/` with `HQ.md` if it does not exist.

Ask which browser the user normally uses. Engines work with Chrome, Edge, Opera,
Opera GX, Brave and Vivaldi (any Chromium browser): pass
`--set browser.channel=opera-gx` (or `edge`, `brave`, ...) when scaffolding, so the
engine window is the browser they know. The engine always uses its OWN profile, so
the user logs in once inside the engine window (tip for Opera / Opera GX users: signing
in to their Opera account there syncs saved passwords for autofill).

## 2. Explain the idea in 3 lines (adapt to their language)

> Normally Claude does repetitive work step by step and burns your usage.
> With kenso, Claude builds you a small program ("engine") once. From then on you
> double-click it (or it runs on a schedule) and it does the work forever - for free.

## 3. Find their first engine

Ask what they repeat (or offer the menu below). If they are unsure, run
`find-automations` on their description of a normal work day.

| They want to... | Skill |
|---|---|
| Automate anything else / their own workflow | `automate` |
| Find what in their work can be automated | `find-automations` |
| Generate images in ChatGPT in bulk | `chatgpt-images` |
| Generate AI videos on web tools in bulk | `ai-video-bot` |
| Write captions, titles, hashtags in bulk | `caption-writer` |
| Make carousels / slides with text | `slide-maker` |
| Edit videos, subtitles, voice-over, slideshows | `video-factory` |
| Post to TikTok | `tiktok-poster` |
| Post to Instagram | `instagram-poster` |
| Post to YouTube Shorts | `youtube-poster` |
| Find trending / best-selling products | `trend-scout` |
| Scrape or watch any website (prices, listings) | `data-harvester` |
| Control a desktop app (not a website) | `desktop-bot` |
| Bot for any other website | `browser-bot` |
| Let a script use AI cheaply | `ai-in-scripts` |
| Run engines automatically every day | `autopilot` |
| Keep track of all engines, save usage | `hq` |
| Fix an engine after a website changed | `fix-bot` |
| A complete money workflow (e.g. TikTok Shop affiliate) | `money-recipes` |

Then hand off to that skill and follow it.

## 4. Set expectations honestly
- Building an engine costs some usage once; running it costs none.
- Logins happen once, by hand, in the engine's own browser window. Passwords are never
  stored. CAPTCHAs are solved by the user when the engine pings them.
- Start small: one engine, tested on 1 item, then scale.
