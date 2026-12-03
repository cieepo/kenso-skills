# Optional: Gemini web adapter (gemini.google.com)

Same engine, different site. Use when the user has Google AI Pro / Gemini (Imagen /
"Nano Banana" image models) instead of ChatGPT. Flow, QA, resume, limits and naming stay
identical; only URLs, selectors and text patterns change.

## Changes in engine.py

```python
LOGIN_URL = _cfg_value("chatgpt.url", "https://gemini.google.com/app")
LOGGED_IN = ['a[aria-label*="Google Account" i]', 'img.gb_P', 'button[aria-label*="Main menu" i]']  # verify
SEL.update({
    "prompt": ['rich-textarea div[contenteditable="true"]', 'div.ql-editor[contenteditable="true"]',
               'div[contenteditable="true"][aria-label*="prompt" i]'],
    "attach_btn": ['button[aria-label*="Upload" i]', 'button[aria-label*="Add files" i]',
                   'button[aria-label*="Open upload file menu" i]'],
    "file_input": ['input[type="file"]'],
    "send": ['button[aria-label*="Send message" i]', 'button.send-button', 'button[aria-label*="Send" i]'],
    "stop": ['button[aria-label*="Stop response" i]', 'button[aria-label*="Stop" i]'],
    "image": ['model-response img[src*="googleusercontent" i]', 'generated-image img', 'single-image img'],
    "download": ['button[aria-label*="Download full size" i]', 'button[aria-label*="Download" i]'],
    "assistant_last": ['model-response >> nth=-1', 'message-content >> nth=-1'],
})
LIMIT_RE = re.compile(r"(reached|hit) (your|the) (daily )?limit|try again (later|tomorrow)|quota", re.I)
REFUSAL_RE = re.compile(r"I can'?t (create|generate|help with) (that|this|images? of)|can'?t make images of", re.I)
```
All selectors: verify on first run with `site_map.py` exactly as in `selectors.md`.

## Differences to expect
- Start prompts with "Create an image of ..." so Gemini picks image generation.
- Gemini usually returns 1024x1024 unless asked; say "tall 9:16 portrait image" and rely
  on the QA orientation check + fix loop; cover-fit finishes the job.
- Downloads may open a menu ("Download full size"); `download_image` falls back to the
  image source if the click does not produce a file.
- Images may carry a visible or invisible (SynthID) watermark - tell the user.
- Separate engine folder + separate browser profile per site (never share profiles).
- Put the site in `chatgpt.url` and name the engine accordingly (e.g. `gemini-images`);
  keep the `chatgpt:` config section name - the code reads it.
