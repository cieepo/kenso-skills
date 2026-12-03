# Handover: letting a new chat continue cheaply

A long chat is expensive: every message re-reads the whole history. Fresh chats are cheap
**if** they can load the state from files. HQ makes that possible.

## The files a new chat reads (in this order, and nothing else first)
1. `~/kenso-automations/HQ.md` - which engines exist, status, folders (a few lines).
2. `<engine>/STATUS.md` - goal, done, next, blocked, gotchas (under ~40 lines).
3. `<engine>/AUTOMATION.md` - how it works, selectors, known issues, changelog.
4. Only if the task needs it: `engine.py`, `config.yaml`, the newest `logs/` file.

## STATUS.md rules
- Snapshot, not diary. Rewrite sections; do not append forever.
- **Done (do not redo)**: dated, one line each, with the file/place where the result lives.
  Include things that were tried and rejected, with the reason (that is what stops repeats).
- **Next**: the first item must be concrete enough to start without questions.
- **Blocked**: what only the user can do (log in, pick a niche, approve a design).
- **Gotchas**: surprises that cost time (site quirks, limits, naming rules, paths).
- The `Live status (auto...)` block is written by `hq_report.py`; do not edit inside the markers.

## End-of-session checklist (do it before the last message)
- [ ] STATUS.md: Done / Next / Blocked / Gotchas updated, `Updated:` date set
- [ ] AUTOMATION.md: Selectors + Changelog current if the engine changed
- [ ] `decisions.md`: a row for each decision with a "Revisit if"
- [ ] `HQ.md` row: Status and How it runs correct
- [ ] `usage-log.md`: one row if the session was substantial
- [ ] Tell the user the one-line prompt for the next chat

## Prompt for the next chat (give this to the user)
```
Continue the engine "<name>". Read ~/kenso-automations/HQ.md, then
~/kenso-automations/<name>/STATUS.md and AUTOMATION.md. Do not re-explore or redo anything
listed under "Done". Start with the first item under "Next".
```
Windows path form: `%USERPROFILE%\kenso-automations\...`. Claude resolves `~` itself.

## When to start a new chat instead of continuing
- The chat is long and the task changes (build -> maintain, engine A -> engine B).
- After a big build: hand over, then test in a fresh chat with a cheaper model.
- Before a different kind of work (design vs. mechanical): switch model, see `model-routing.md`.

## Multiple engines / projects
HQ.md is the index; each engine owns its STATUS.md. A chat that touches two engines reads both
STATUS files, not both folders. Cross-engine facts (shared account, shared niche, shared
brand voice) go in `decisions.md` with the engine column set to `all`.
