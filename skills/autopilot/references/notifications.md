# Notifications: get pinged on your phone

Engines already call `kenso_kit.notify` on `human_needed`, `run_failed` and (optionally)
`run_summary` (`config.yaml` > `notify.on`). Nothing is sent until one channel is configured.
Configure **once for all engines** in `~/kenso-automations/_shared/notify.env`
(Windows: `%USERPROFILE%\kenso-automations\_shared\notify.env`). An engine's own `.env` overrides it.
Secrets live only in these files, never in `config.yaml`, never in chat logs you share.
Use any one channel (or several).

## Option 1: ntfy (easiest, free, no account)
1. Install the **ntfy** app (Android / iOS).
2. In the app: Subscribe to topic, pick a long random name, e.g. `kenso-7f3a9c2b1d`
   (anyone who knows the name can read it, so make it unguessable).
3. `notify.env`:
```
NTFY_TOPIC=kenso-7f3a9c2b1d
```

## Option 2: Telegram bot (also allows YES/NO approvals before posting)
1. In Telegram search **@BotFather**, send `/newbot`, choose a name and a username ending in `bot`.
   BotFather replies with a token like `123456:ABC-DEF...`.
2. Open your new bot in Telegram and press **Start** (send any message, e.g. `/start`).
3. Put the token in `notify.env`:
```
TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
```
4. Find your chat id: Claude runs, inside any engine folder:
   `.venv\Scripts\python -c "from kenso_kit.config import load_config; load_config('config.yaml'); from kenso_kit.notify import telegram_chat_ids; print(telegram_chat_ids())"`
   (it loads `notify.env` itself). It prints `[('123456789', 'yourname')]`; an empty list means you
   did not press Start on the bot yet. Add:
```
TELEGRAM_CHAT_ID=123456789
```
5. Test (below). The bot only answers the chat id you configured; do not add it to groups.
   `require_approval: true` engines send the final screenshot and wait for your YES / NO here.

## Option 3: Discord webhook
1. Discord: Server Settings > Integrations > Webhooks > New Webhook > choose a channel > Copy Webhook URL.
2. `notify.env`:
```
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
```
The URL is a secret (anyone with it can post to your channel).

## Test
```bash
cd ~/kenso-automations/<engine>
python main.py doctor --ping          # prints configured channels and sends "Test notification"
```
No ping arrives? Check: token/chat id typos; you pressed Start on the bot; the file is saved as
`notify.env` (not `notify.env.txt`); phone notifications allowed for the app.

## What the messages look like
`[engine-name] Stopped - needs you: <reason>` (+ screenshot), `Run finished with problems: 8 done,
2 failed. Failed: P1042, P1043`. Choose the noise level in `config.yaml`:
```yaml
notify:
  on: [human_needed, run_failed]          # quiet: only when you must act
  # on: [human_needed, run_failed, run_summary]   # also a daily "all fine" line
```

## Health ping when the schedule itself breaks
An engine that never starts cannot notify. `schedule.py check --notify` compares schedules with
reality (task missing, no run for 2 intervals, last exit code 2/3) and pings. It needs `requests`,
so run it with an engine's Python, scheduled once a day, see `maintenance.md`.

## Privacy
Messages contain engine names and job ids, screenshots can show account pages. Send them only to
your own private chat/channel. Do not paste tokens into chats; write them into the file yourself,
or ask the user to.
