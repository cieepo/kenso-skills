# Model per step
<!-- Which Claude model / runtime AI does which kind of step. Tiers are stable, model names change: edit the Examples column. -->

| Step type | Tier | Examples (edit) | Notes |
|---|---|---|---|
| Mechanical: rename files, edit CSV/JSON, run commands, read logs, update docs | cheap | Haiku-class | Never use the strongest model for this |
| Patch a selector, small bug fix, `fix-bot` first pass | cheap-standard | Haiku/Sonnet-class | Escalate after 2 failed loops |
| Build or change an engine, write engine.py, tests | standard | Sonnet-class | Default |
| Architecture, new workflow design, money strategy, hard debugging, security review | strongest | Opus-class | Few, high-value calls |
| Weekly CEO review | standard | Sonnet-class | Reads files only |

## Runtime AI inside engines (costs usage every run - keep minimal)
| Engine | Step | Choice | Why |
|---|---|---|---|
