<div align="center">

<img src="assets/banner.png" alt="kenso-skills - Claude builds it once. Your PC runs it forever." width="100%">

<br/>

**Stop paying Claude usage for the same task every day.**<br/>
These skills make Claude Code build you a small program that does the task *for* you, forever, at zero usage.

<br/>

[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-7C5CFF?style=for-the-badge)](#-install-in-60-seconds)
[![20 skills](https://img.shields.io/badge/skills-20-00D6AA?style=for-the-badge)](#-all-20-skills)
[![Windows | macOS | Linux](https://img.shields.io/badge/Windows%20%7C%20macOS%20%7C%20Linux-1f2433?style=for-the-badge)](#-faq)
[![No API keys](https://img.shields.io/badge/API%20keys-not%20needed-1f2433?style=for-the-badge)](docs/HOW-IT-WORKS.md)
[![MIT](https://img.shields.io/badge/license-MIT-1f2433?style=for-the-badge)](LICENSE)

[Install](#-install-in-60-seconds) ·
[First engine](#-your-first-engine-in-5-minutes) ·
[All skills](#-all-20-skills) ·
[Examples](#-what-you-can-say) ·
[How it works](docs/HOW-IT-WORKS.md) ·
[FAQ](#-faq)

</div>

---

## 💡 The idea in 20 seconds

Claude Code can post on TikTok, make images in ChatGPT or edit videos for you. But if
Claude does it **step by step, every day**, every click costs usage, and your limit runs out fast.

**kenso-skills flips it around:**

<table>
<tr>
<td width="33%" align="center"><h3>1. You describe it</h3>"Post the videos from this folder to TikTok every evening with the caption from the .txt file."</td>
<td width="33%" align="center"><h3>2. Claude builds an engine</h3>A tiny program on your PC, tested with you on 1 item. Uses some usage <b>once</b>.</td>
<td width="33%" align="center"><h3>3. It runs forever</h3>Double-click <code>run.bat</code> or let it run on a schedule. <b>0 usage</b>, every day.</td>
</tr>
</table>

The engine works like a careful person: it opens **its own Chrome window**, uses the website
you already use, types at human speed, keeps daily limits and pings your phone when it needs
you. **No API keys, no developer accounts, no coding.**

<img src="assets/showcase.png" alt="Real output of two kenso engines: carousel slides and a voiced video with subtitles" width="100%">

<sub>Real output: a <code>slide-maker</code> engine rendered the carousels from a CSV, a <code>video-factory</code> engine turned them into voiced videos with subtitles. No AI, no usage, 12 seconds.</sub>

---

## 🚀 Install in 60 seconds

You need [Claude Code](https://claude.com/claude-code) (terminal, desktop app or IDE).

**Option A - plugin (recommended).** Type these two lines into Claude Code:

```text
/plugin marketplace add cieepo/kenso-skills
```
```text
/plugin install kenso@kenso-skills
```

Restart Claude Code. Done - all skills are available as `/kenso:<skill>`.

<details>
<summary><b>Option B - one-line installer</b> (copies the skills into <code>~/.claude/skills</code>)</summary>

<br/>

Windows (PowerShell):
```powershell
irm https://raw.githubusercontent.com/cieepo/kenso-skills/main/install.ps1 | iex
```
macOS / Linux:
```bash
curl -fsSL https://raw.githubusercontent.com/cieepo/kenso-skills/main/install.sh | bash
```
With this option the commands are shorter: `/start`, `/automate`, `/tiktok-poster` ...
</details>

<details>
<summary><b>Option C - manual</b></summary>

<br/>

Download this repo (green **Code** button -> **Download ZIP**), unzip, and copy every folder
from `skills/` into `C:\Users\<you>\.claude\skills\` (Mac/Linux: `~/.claude/skills/`).
</details>

> **Update later:** `/plugin marketplace update kenso-skills`. Your existing engines keep working - each one has its own copy of everything it needs.

---

## 🏁 Your first engine in 5 minutes

1. Open Claude Code and type:
   ```text
   /kenso:start
   ```
   It checks your PC (Python, Chrome, ffmpeg - and tells you the one command to install anything missing), then asks what you want to automate.
2. Describe the boring task in normal words. Show a screenshot if you can.
3. Claude builds the engine in `C:\Users\<you>\kenso-automations\<engine-name>\` and tests it with you on **one** item.
4. From now on:

   | Double-click | What happens |
   |---|---|
   | `setup.bat` | one-time install (done for you during the build) |
   | `login.bat` | the engine's own browser opens - you log in **by hand**, once |
   | `run.bat` | the engine does all the work in your list |
   | `status.bat` | shows what's done, waiting, failed |

5. Want it fully automatic? `/kenso:autopilot run my engine every day at 18:00`.

---

## 🧰 All 20 skills

Type `/kenso:<name>` - or just describe what you want; Claude picks the right skill by itself.

### Core - the engine builders

| Skill | What it does for you |
|---|---|
| **`start`** | Checks your computer, explains everything, sends you to the right skill. **Start here.** |
| **`automate`** | ⭐ The heart of the repo. Turns **any** repetitive task into a double-click engine: interview -> build -> test on 1 item -> hand over. |
| **`find-automations`** | Looks at your work or project and lists everything that could run as a script instead of eating your usage - ranked by how much you save. |
| **`hq`** | Your headquarters: one list of all engines, status of each, handover notes, which AI model for which step, weekly "CEO review". |
| **`autopilot`** | Runs engines on a schedule (every day at 9:00, every 2 hours...) and pings you on Telegram / Discord / ntfy if something needs you. |
| **`fix-bot`** | A website changed and the engine broke? Reads the engine's notes + the error screenshot and repairs it with minimal usage. |

### Engines for any app or website

| Skill | What it does for you |
|---|---|
| **`browser-bot`** | Builds a bot for **any** website or web app - learns the page once, then clicks, types and uploads like you would. |
| **`desktop-bot`** | Controls normal desktop programs (e.g. the ChatGPT app, CapCut, Excel) without Claude watching the screen. |
| **`ai-in-scripts`** | When a step needs "thinking" (choose, write, rate), the engine asks AI in **one cheap batched call** instead of you paying per item. |

### Content creation

| Skill | What it does for you |
|---|---|
| **`chatgpt-images`** | Generates images in **ChatGPT** from a list of prompts - through the **ChatGPT desktop app** (free, your normal ChatGPT plan, no API key) or the website. Reference photos, exact sizes, auto-save, quality checks and automatic "fix this" re-prompts. |
| **`ai-video-bot`** | The same for AI video websites (Sora, Veo, Kling, Runway, ...): queue of prompts -> finished clips in a folder. |
| **`caption-writer`** | Hundreds of titles, captions, hashtags and descriptions for TikTok / Instagram / YouTube in one go, in any language. |
| **`slide-maker`** | Carousels and slides with **pixel-perfect text** (prices, hooks, CTAs) placed by code in the platform's safe zones - no more "move the text up" loops. |
| **`video-factory`** | Slideshow videos with zoom effects, music, **auto subtitles**, free AI voice-over in many languages, cutting long videos into clips. |

### Posting

| Skill | What it does for you |
|---|---|
| **`tiktok-poster`** | Posts videos and photo carousels through TikTok Studio: caption, hashtags, schedule, **TikTok Shop product link**, drafts, several accounts. |
| **`instagram-poster`** | Posts Reels and carousels on Instagram from a folder. |
| **`youtube-poster`** | Uploads Shorts and videos through YouTube Studio: title, description, visibility, schedule. |

### Data and money

| Skill | What it does for you |
|---|---|
| **`trend-scout`** | Finds what is trending and selling right now (products, hashtags, sounds) and saves a fresh list every day. |
| **`data-harvester`** | Collects data from any website (prices, listings, offers), watches for changes and pings you. |
| **`money-recipes`** | Complete money workflows that chain the engines together: TikTok Shop affiliate, faceless shorts channel, clip repurposing, print-on-demand, theme pages. |

---

## 💬 What you can say

Just talk to Claude. A few real examples:

```text
/kenso:automate every morning take the videos from D:\Clips, add the caption from the .txt file with
the same name and post them to my TikTok, max 3 per day, between 12:00 and 21:00
```
```text
/kenso:chatgpt-images I have 40 product photos in a folder. For each one make 4 realistic lifestyle
pictures in ChatGPT, 9:16, no text, and save them named by product id
```
```text
/kenso:money-recipes set up a TikTok Shop affiliate system for gadgets in Poland, start with 2 posts a day
```
```text
/kenso:find-automations here is what I do every day: ...  - what can run as a script?
```
```text
/kenso:video-factory turn every folder in "slides" into a 20-second 9:16 video with zoom, music and
Polish voice-over from script.txt, with subtitles
```
```text
/kenso:fix-bot tiktok-poster stopped working today
```

---

## 🔍 How it works

```mermaid
flowchart LR
    A["You describe the task"] --> B["Claude builds the engine<br/>(once)"]
    B --> C["Test on 1 item"]
    C --> D["run.bat / schedule"]
    D --> E["Works every day<br/>0 usage"]
    E -. "website changed" .-> F["fix-bot"]
    F -.-> D
```

Every engine is a folder with the same simple shape:

```text
kenso-automations/
├── HQ.md                    ← list of all your engines
└── tiktok-poster/
    ├── setup.bat            ← once
    ├── login.bat            ← once, you log in by hand
    ├── run.bat              ← every day (or on a schedule)
    ├── status.bat           ← what's done / failed
    ├── config.yaml          ← settings with notes (limits, hours, style)
    ├── inbox/               ← your to-do list (or jobs.csv)
    ├── output/              ← results
    ├── logs/                ← what happened + screenshots of problems
    └── README.md            ← the manual, in your language
```

What every engine does automatically:

- ✅ remembers what is done - never posts the same thing twice, continues after a crash
- ✅ retries failed items after the batch, gives up after 3 tries and tells you why
- ✅ human pace, daily limits, working hours
- ✅ **dry-run** mode - rehearses everything and stops before the final click
- ✅ optional **approval mode** - sends you a screenshot on Telegram, posts only after your "YES"
- ✅ pings your phone when it needs you (login, verification) and waits for you
- ✅ screenshot + log of every problem, so fixing costs almost nothing

More: [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md)

---

## ✅ What has been tested (and how)

Honest status, so you know what to expect. "Live" = run on real accounts (Polish UI, Opera GX
and Chrome, Windows 11) with nothing published - the engines stop right before the final click.

| Skill | Status |
|---|---|
| `chatgpt-images` | **Live** in the ChatGPT desktop app: prompt -> image -> saved 1080x1920 file in ~50 s. Website mode tested logged-out + on a mock; API mode on a mock server. |
| `tiktok-poster` | **Live** up to the Post button: upload, caption, visibility, popups, cookie banner. |
| `instagram-poster` | **Live** up to Share: create flow, Reel, caption. |
| `youtube-poster` | **Live** up to the Save button: upload, title, description, "made for kids", all steps, checks complete, private visibility. |
| `trend-scout`, `data-harvester` | **Live** on public sites (Google Trends, Amazon best sellers, test sites). |
| `slide-maker`, `video-factory`, `caption-writer` | **Live** end to end (real slides, voiced videos with subtitles, captions) - see the showcase above. |
| `automate` kit | 22 automated tests incl. a real browser; double-click `setup.bat` / `run.bat` / `status.bat` verified. |
| others (`browser-bot`, `desktop-bot`, `ai-in-scripts`, `hq`, `autopilot`, `fix-bot`, `find-automations`) | Scripts tested on local pages / apps (Notepad, Calculator) and sample engines. |

Websites change. When something moves, the engine stops safely with a screenshot and
`/kenso:fix-bot` repairs it.

---

## 🛡️ Safe by design

- **You log in by hand**, once. Engines never see, type or store passwords.
- **CAPTCHAs and verifications are yours**: the engine stops, pings you, waits, continues.
- **Human pace and daily caps** on by default. One browser profile per account.
- **Everything runs on your computer.** Your data stays with you.

Read [docs/SAFETY.md](docs/SAFETY.md) before automating social accounts.

---

## ❓ FAQ

<details><summary><b>Do I need to know how to code?</b></summary><br/>No. You describe the task, Claude builds and tests the engine, you double-click <code>run.bat</code>. Every engine comes with a plain-language manual.</details>

<details><summary><b>Does it really cost zero usage?</b></summary><br/>Running an engine is plain Python on your PC - no Claude usage. Building it costs some usage once. Steps that need judgment use one small batched AI call per run.</details>

<details><summary><b>Do I need API keys or a developer account?</b></summary><br/>No. Engines use the normal websites in their own Chrome window, like you do. Keys are optional.</details>

<details><summary><b>Windows, Mac or Linux?</b></summary><br/>All three. Windows gets <code>.bat</code> files, Mac/Linux <code>.sh</code> files.</details>

<details><summary><b>Does it work with the ChatGPT desktop app?</b></summary><br/>Yes - on Windows that is the default for image generation. The engine drives the app you are already logged into (free, your normal ChatGPT plan, no API key), types the prompt, waits for the image and saves it. Don't use the mouse while it works, or schedule it for when the PC is idle.</details>

<details><summary><b>I use Opera GX / Opera / Edge / Brave, not Chrome. Does it work?</b></summary><br/>Yes. Engines run in any Chromium browser: Chrome, Edge, Opera, Opera GX, Brave, Vivaldi. Tell Claude which one you use (or set <code>browser.channel: opera-gx</code> in <code>config.yaml</code>). The engine opens its own window of that browser with its own profile, so you log in there once. Opera users: sign in to your Opera account in that window and your saved passwords sync over.</details>

<details><summary><b>What if TikTok or ChatGPT changes its website?</b></summary><br/>The engine stops safely, saves a screenshot and pings you. <code>/kenso:fix-bot &lt;engine&gt;</code> repairs it in minutes.</details>

<details><summary><b>Can it post on several accounts?</b></summary><br/>Yes - one engine folder per account, each with its own browser login and limits.</details>

<details><summary><b>Is income guaranteed?</b></summary><br/>No. The engines remove the boring work; results depend on your niche, consistency and the platforms' rules.</details>

More answers: [docs/FAQ.md](docs/FAQ.md) · Problems: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)

---

## 🧑‍💻 For builders

- [CONTRIBUTING.md](CONTRIBUTING.md) - skill style guide
- [`skills/automate/references/conventions.md`](skills/automate/references/conventions.md) - the engine contract every skill follows
- [`skills/automate/kit/kenso_kit/`](skills/automate/kit/kenso_kit) - the shared Python kit (queue, browser, pace, notifications, cheap AI, media), with tests

---

<div align="center">

<img src="assets/icon.png" width="64" alt="kenso"><br/>
<b>made by kenso</b><br/>
<sub>If this saved you time, star the repo ⭐ and share it with someone who still clicks everything by hand.</sub>

</div>
