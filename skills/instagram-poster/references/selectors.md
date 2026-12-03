# instagram.com create-flow selectors - verify on first run

Selectors live in `engine.py` `SEL` (2-3 fallbacks each). Instagram uses generated
class names: never use them. Prefer `aria-label` on the nav icons, role + name inside
the dialog, and visible text. Instagram's interface language follows the account
setting; selectors assume **English** - ask the user to switch the account language to
English, or translate the text fallbacks (Next, Share, Add location...).

| Step | Key | Primary | Notes |
|---|---|---|---|
| Logged in | `LOGGED_IN` | `svg[aria-label="New post"]` | left nav |
| Create | `create` / `create_post` | `svg[aria-label="New post"]` -> link "Post" | submenu (Post / Live / Ad) appears on newer UIs |
| File | `file_input` | `[role="dialog"] input[type="file"]` | `multiple` for carousels |
| Reels note | `ok_popup` | dialog button "OK" | "Video posts are now shared as reels" |
| Crop | `crop_btn` | `svg[aria-label="Select crop"]` | options Original / 1:1 / 4:5 / 16:9 |
| Next | `next` | dialog `role=button` "Next" | twice: crop -> edit -> caption |
| Caption | `caption` | `div[aria-label="Write a caption..."][contenteditable]` | Lexical editor |
| Discard guard | `discard_cancel` | "Discard post?" -> Cancel | only if a key press triggered it |
| Location | `location` / `location_item` | `input[name="creation-location-input"]` | results are list buttons |
| Collaborators | `collab_open` / `collab_search` / `collab_item` / `collab_done` | "Add collaborators" | exact username match |
| Share | `share` | dialog `role=button` "Share" | |
| Success | `success` | "Your reel has been shared." / "Post shared" | animated checkmark image |
| Post URL | profile page | `a[href*="/p/"]`, `a[href*="/reel/"]` | pinned posts (pin icon) are skipped |
| Live check | `live` / `unavailable` | `article video`, `article img` | "Sorry, this page isn't available." |

List-item selectors carry `:visible`: `kenso_kit` `Browser.find()` tests only the first
match of each selector, and Instagram keeps hidden lists in the dialog.

## Verify / re-learn
```bash
cd <engine folder>
python "<skills>/browser-bot/scripts/site_map.py" "https://www.instagram.com/" \
    --profile state/browser-profile --wait-for 'svg[aria-label="New post"]'
python "<skills>/browser-bot/scripts/site_map.py" "https://www.instagram.com/" \
    --profile state/browser-profile --pause --scope '[role="dialog"]' --text
```
With `--pause`: the user clicks New post, picks a test file, clicks Next twice by hand,
then presses Enter in the terminal - the caption screen gets mapped. Nobody clicks
Share. Copy the `=>` selectors into `SEL` (new best first, old working one as fallback),
run `python main.py run --dry-run --once`, update AUTOMATION.md with today's date.

## Known behaviours
- First upload after login may show "Turn on notifications" / "Save your login info" -
  the user dismisses them once during `login.bat`.
- Large Reels: "Sharing..." can take minutes; `share_timeout_minutes` (default 10).
- Carousel aspect applies to all items; mixed video/photo carousels are allowed.
- A post shared while the engine timed out is still a post: the engine says so in the
  error ("check the profile by hand before retrying") to avoid double posts.

## Live check 2026-12-03 (real account, Polish UI, Opera GX, dry run)
Full flow verified up to Share: New post -> Select from computer -> Next -> Next -> caption.
- Translated labels used by the engine: "Nowy post", "Wybierz z komputera", "Dalej",
  "Udostępnij", "Wybierz kadrowanie" (EN + PL fallbacks in `SEL`).
- Logged-in proof that works in every language: `a[href*="/direct/inbox"]`.
