# Interview - get the full picture in one round

Ask only what you do not know yet. Bundle questions in ONE message (AskUserQuestion
when available, options where possible). Never more than 5.

## The 5 questions

1. **Walk me through it once.** "What exactly do you do today, click by click, for ONE
   item? Which website/app, which buttons?" (A screenshot or screen recording is gold.)
2. **Where does the work come from?** A folder of files, a spreadsheet, a list of links,
   a website you check, an idea you type? -> becomes the queue (`jobs.csv`, `jobs.xlsx`,
   `inbox/`).
3. **What does "done" look like?** Posted publicly / saved as draft / file in a folder /
   row in a sheet / message sent. Any quality rules (sizes, text position, language,
   hashtags, product link)?
4. **How much and how often?** Items per day, which hours, how many accounts. -> limits,
   active hours, one profile per account, `autopilot` later.
5. **Anything that needs judgment?** Choosing, writing, rating. -> the only AI steps;
   decide model/provider with `ai-in-scripts`.

## Good defaults (don't ask, just use, mention them in the plan)

- Queue: `jobs.csv` (opens in Excel) unless items are files -> `inbox/`.
- Limits: conservative (`per_day` close to what a busy human would do).
- Visible browser window (headless only after it is proven).
- Notifications: off until the user wants pings; offer Telegram/ntfy setup at hand-over.
- Dry-run first, approval mode (`require_approval: true`) for anything public or paid
  until the user trusts the engine.

## Red flags to clarify before building

- Accounts the user does not own, or mass-created accounts -> only their own accounts.
- "Do it 1000 times an hour" on a social site -> explain limits keep the account alive.
- Payment / purchases -> always `require_approval: true`.
