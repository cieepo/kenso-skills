---
name: money-recipes
description: Ready end-to-end automation pipelines for making money with content, built from kenso engines - TikTok Shop affiliate posts, faceless shorts channels, repurposing long videos into clips, print-on-demand listings, theme pages with carousels. Use when the user asks "how can I make money with Claude/automation", "set up a TikTok Shop affiliate system", "build me a faceless channel", "automate my content business", "what side hustle can I automate", or wants several engines chained into one money workflow.
---

# money-recipes - chain engines into a business

A recipe is a chain of small engines (each built with `automate` or a ready skill)
linked by folders/CSVs, plus a schedule and a weekly review. Claude builds each link
once; afterwards the whole chain runs at zero usage, and Claude is only called for
the few judgment steps (batched, cheap) and for repairs.

## Workflow

1. **Pick the recipe** with the user (menu below). Ask: niche, language/country,
   accounts they already own, hours per week they can give, budget (most recipes
   start at 0 extra cost).
2. **Read the recipe file** in `references/` and show the user the chain diagram and the
   daily schedule in 10 lines. Be honest: no income is guaranteed; results depend on
   niche, consistency and the platform's rules.
3. **Build link by link, test each on 1 item** before building the next one
   (`automate` workflow). Order = data first, then production, then posting.
4. **Wire the folders**: each engine's `queue.source` points at the previous engine's
   `output/` (or a shared CSV). Keep engines small and separate.
5. **Schedule** the chain with `autopilot` (staggered times: data -> production ->
   posting) and register everything in `hq`.
6. **Weekly review** (`hq` CEO review): what was posted, what sold/performed, what failed,
   what to change. Feed winners back into the data step.

## Recipes

| Recipe | Earns from | Engines | File |
|---|---|---|---|
| TikTok Shop affiliate | commission per sale | trend-scout -> chatgpt-images -> slide-maker -> caption-writer -> tiktok-poster | `references/tiktok-shop-affiliate.md` |
| Faceless shorts channel | creator programs, affiliate links, sponsors | caption-writer (scripts) -> video-factory (voice, visuals, subtitles) -> tiktok/youtube/instagram-poster | `references/faceless-shorts.md` |
| Clip repurposing | creator programs, clipping campaigns, own funnel | video-factory (transcribe, pick moments, cut, subtitle) -> posters | `references/clip-repurposing.md` |
| Print-on-demand / digital products | product sales | trend-scout -> chatgpt-images (designs) -> slide-maker (mockups) -> browser-bot (listing upload) | `references/print-on-demand.md` |
| Theme page carousels | page growth -> affiliate / shoutouts / creator funds | data-harvester or AI ideas -> slide-maker -> instagram/tiktok-poster | `references/theme-pages.md` |

## Rules for every recipe

- Own accounts only, human pace, conservative daily caps (grow volume slowly; new
  accounts post less). One browser profile per account.
- Follow each platform's rules on AI-generated content labels and affiliate disclosure.
- `require_approval: true` for the first week of posting; switch it off once trusted.
- Judgment steps (pick products, write hooks) are batched: one AI call per day,
  not one per item. See `ai-in-scripts`.
- Measure: every engine's results land in `state/`; `hq/scripts/hq_report.py` sums them.
