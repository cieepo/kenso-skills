# Prompting images that sell

## Anatomy of a good prompt (one paragraph, this order)
1. **Medium + realism**: "Photo-realistic product photo", "iPhone-style candid photo",
   "studio packshot", "flat-lay from above".
2. **Subject, exactly**: "the sunset mood lamp from the reference photo (round white base,
   orange glass dome)". Name colours, materials, shape. With a ref photo say "from the
   reference photo - keep its exact shape, colour and logo placement".
3. **Scene + props**: "on a light oak desk next to a small plant and a closed laptop".
4. **Light + camera**: "warm evening window light, soft shadows, 35 mm, shallow depth of field".
5. **Composition + empty space**: "product in the lower half, empty clean upper third for a
   headline". This is what makes `slide-maker` text look designed.
6. **Format**: the engine adds "Make it a tall vertical 9:16 portrait format image." and
   "No text, letters, logos or watermarks" (unless the prompt mentions text).

Example:
> Photo-realistic product photo of the sunset mood lamp from the reference photo (keep its
> exact shape and colours) on a light oak desk beside a small pothos plant, warm evening
> window light, soft shadows, 35 mm lens, shallow depth of field, product in the lower half,
> calm empty upper third of the frame.

## Consistent style across a carousel
- Put the shared style in `chatgpt.prefix` (house style): "Shot on a phone, natural light,
  warm neutral palette, minimal Scandinavian interior."
- Same `group` for all slides of one carousel: same chat -> ChatGPT keeps the look.
  Later rows can say "Same desk and light as before, now ..." .
- Same reference photo on every slide where the product appears.
- Vary ONE thing per slide (angle, colour of the lamp, room) - not everything.

## Text-free backgrounds (when slide-maker adds the words)
- Say where the empty space is: "empty upper third", "plain wall on the left half".
- Avoid busy patterns behind the text zone; ask for "soft, out-of-focus background".
- Dark text style (`editorial`, `box`) -> light backgrounds; white text (`bold`, `clean`) ->
  mid/dark backgrounds or let `bg_dim` darken them.
- Do not ask for "a poster" or "a TikTok slide" - you get fake UI and gibberish text.

## When text in the image is really needed
Keep it to 1-4 words, in quotes, with font and placement: `bold white sans-serif text
"UNDER $20" centered in the upper third`. Check spelling yourself (the engine cannot read
text) and correct with the `fix` column. Prefer slide-maker.

## Fix prompts (the `fix` column)
One change per fix, concrete, positive:
- good: "make the lamp glow purple", "move the lamp to the right third", "remove the mug"
- bad: "make it better", "more realistic and also change the background and the angle"
The engine wraps it: "Same picture, change only this: <fix>. Keep the scene, the product,
the wording, the font and the 9:16 portrait size exactly the same."

## Sizes
ChatGPT returns ~1024x1536 (portrait), 1536x1024 (landscape) or 1024x1024. The engine
cover-fits to the target (1080x1920 crops a little off the sides - keep the product
centred, "leave margin on both sides"). 4:5 (1080x1350) crops top/bottom of portrait.

## Product photos and honesty
Show the real product (reference photo). Do not invent features, sizes or accessories that
do not ship. Affiliate/TikTok Shop rules: content must match the product page.
