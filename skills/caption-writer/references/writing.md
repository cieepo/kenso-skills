# Writing captions that work

## Structure
1. **Hook line** (first ~100 chars, shows before "more"): curiosity, POV, problem or result.
   "POV: you finally fixed your messy desk", "I didn't expect this $12 box to...".
2. **One line of value**: the benefit from the data (`{benefit}`), concrete numbers.
3. **CTA**: one question or action ("Which one would you get?", "Save this for later").
4. **Hashtags**: 1 broad (#tiktokmademebuyit) + 2-4 niche (#cablemanagement #desksetup).
   Specific beats popular. No banned/spam tags.

## Spintax tips
- `{a|b|c}` picks one option per id (stable: re-running gives the same caption).
- Nest: `{I {love|need} this|This is it}`. Fields: `{product}`, `{price}`, any csv column.
- 4 patterns x 3 slots x 3 options = 100+ distinct captions. Avoid options that read
  badly with every product ("This {product} is..." breaks on plurals - add a
  `product_phrase` column like "these strips" when needed).
- Empty fields vanish cleanly; keep punctuation inside the option, not around the field.

## AI mode tuning
- `tone` and `niche` go straight into the prompt; 3-6 words each ("casual, honest, Gen Z").
- Put good examples into the data: a column `example` with one caption the user loves
  for the first row steers the whole batch.
- The prompt already forbids false claims, "link in bio" for TikTok Shop, more than
  1-2 emoji and generic tags; the banned-words pass runs afterwards anyway.
- Cost: one call per 40 rows per platform per language (`chunk`). 200 products x 2
  platforms x 1 language = 10 calls with the cheapest model (haiku via the claude CLI).

## CTA library
Edit `cta` lists per language in `caption_templates.json`. Rotate 4-8 CTAs; the same CTA
on every post looks automated. Match the platform: questions for comments (TikTok),
"save this" for carousels (Instagram), "subscribe for part 2" for Shorts.

## Multi-language
- `langs: [en, pl]` writes every row in both languages; `lang` column = per-row language.
- Templates: one block per language code. AI mode writes natively in each language.
- Polish/German/Spanish templates ship as starters - have a native speaker read them once.
