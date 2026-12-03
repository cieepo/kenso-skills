# Contributing / skill style guide

Every skill in this repo follows the same rules so Claude loads little, acts precisely,
and every engine looks the same to the user.

## Folder

```
skills/<skill-name>/
  SKILL.md            required - short, imperative, < ~200 lines
  references/*.md     details loaded only when needed (progressive disclosure)
  scripts/*.py        helpers Claude RUNS (tested, with --help)
  templates/...       files Claude COPIES into an engine (engine.py, config snippets)
```

## SKILL.md

```markdown
---
name: <skill-name>                      # kebab-case, same as the folder
description: <what it does + WHEN to use it, with the trigger phrases users actually say>
---
```
- English. Written to Claude, in the imperative ("Scaffold the engine with ...").
- First section: what the engine does and the zero-usage principle in 2-3 lines.
- Then a numbered workflow: understand -> scaffold (`automate/scripts/new_engine.py`)
  -> write engine.py from this skill's template -> test (doctor, login, dry-run, once)
  -> hand over (README.md, AUTOMATION.md, offer `autopilot`).
- Link references explicitly: "see `references/selectors.md`".
- Paths: `<this skill folder>/scripts/x.py` for own files, `<skills>/<other-skill>/...` for
  other kenso skills (never repo-relative paths - installs differ).
- Scaffold with `python "<skills>/automate/scripts/new_engine.py" <name> --skill <this-skill>`
  so the skill's `templates/` (engine.py, jobs.csv, helpers, `config*.yaml` snippet) are
  copied in one step; `--add` for extra files, `--set key=value` for config values.
- No marketing fluff, no emojis.

## Engines built by skills

Must follow `skills/automate/references/conventions.md` (the contract): layout, CLI,
queue, state, human-needed handling, logs, AUTOMATION.md. Use `kenso_kit`, never copy
its code into templates. Selectors: 2-3 fallbacks each, preferring role/aria/data-e2e.

## Hard rules

- No API keys required for the default path; act like a person in the browser/app.
- Never solve or bypass CAPTCHAs, never store passwords, own accounts only.
- Conservative default limits and human pace.
- Every script you ship must run: `python -m py_compile` clean and, where possible,
  a smoke test that needs no accounts.
