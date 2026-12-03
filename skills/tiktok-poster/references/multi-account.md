# Several TikTok accounts

## One engine folder per account
```
kenso-automations/
  tiktok-shop-main/     state/browser-profile = logged in as @shop_main
  tiktok-lamps/         state/browser-profile = logged in as @lamps_daily
  tiktok-gadgets/       ...
```
- Scaffold each with `new_engine.py tiktok-<account> --browser --queue inbox`, copy the
  same `engine.py` / `check_posts.py`, set `engine.name` and `tiktok.username`.
- Each folder has its own `login.bat`: the user logs in to ONE account per folder.
  Never copy a `state/` folder between engines (it contains the login).
- Content for several accounts from one producer: the producer engine writes to each
  account's `inbox/` (or each account uses `queue.source: ../producer/output/<account>`).
  Never post the identical file on two accounts - vary hook, cover, caption, music.

## Stagger, do not sync
| Setting | Account 1 | Account 2 | Account 3 |
|---|---|---|---|
| `schedule.active_hours` | 09:00-13:00 | 13:00-18:00 | 18:00-22:30 |
| `tiktok.start_jitter_minutes` | [0, 20] | [0, 20] | [0, 20] |
| `tiktok.min_gap_minutes` | 180 | 180 | 180 |
| autopilot | every 3 h | every 3 h, offset 1 h | every 3 h, offset 2 h |

Two engines may run at the same time (different profiles), but the PC must stay
responsive: prefer offsets so only one browser posts at once.

## Caps and warm-up
- New account (week 1-2): `per_day: 1`, posts by hand in the app sometimes too.
- Established: `per_day: 2-3`; raise by 1 per clean week; stay <= 10/day.
- `per_run: 1` with a schedule is the most natural rhythm.
- Same IP for many accounts is normal for a household but not for 20 accounts;
  the engine does not change IPs or fingerprints and must not be used to evade bans.

## When TikTok pushes back
CAPTCHA, "verify it's you", "too many attempts", or posts stuck in review: the engine
stops with exit code 2 and pings. Have the user handle it in the window, then lower
`per_day` and widen `min_gap_minutes` for a week. Never automate around it.
