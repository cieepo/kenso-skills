"""Real browser smoke test against a local HTML page (no internet, no accounts)."""
import pytest

pytest.importorskip("playwright")

from kenso_kit.browser import Browser  # noqa: E402
from kenso_kit.pace import Pace  # noqa: E402

PAGE = """<html><body>
<h1>Upload</h1>
<button aria-label="Open uploader" onclick="document.getElementById('f').style.display='block'">Open</button>
<div id="f" style="display:none">
  <input type="file" id="file" style="display:none" onchange="document.getElementById('name').innerText=this.files[0].name">
  <div id="cap" contenteditable="true"></div>
  <span id="name"></span>
  <button data-e2e="post" onclick="document.body.insertAdjacentHTML('beforeend','<p id=done>Posted</p>')">Post</button>
</div>
</body></html>"""

CAPTCHA = "<html><body><p>Please verify you are human</p></body></html>"


def test_flow(tmp_path):
    (tmp_path / "p.html").write_text(PAGE, encoding="utf-8")
    (tmp_path / "v.mp4").write_bytes(b"x")
    pace = Pace(action_delay=(0, 0), typing_delay_ms=(0, 1))
    with Browser(tmp_path / "profile", channel=None, headless=True, logs=tmp_path / "logs", pace=pace) as b:
        b.goto((tmp_path / "p.html").as_uri())
        b.click(['role=button[name="Does not exist"]', 'role=button[name="Open uploader"]'])
        b.upload(tmp_path / "v.mp4", input_selectors="#file")
        b.fill(["#missing", "#cap"], "hello\nworld #fyp")
        b.click(['[data-e2e="post"]'])
        b.wait_for("#done", timeout=5000)
        assert b.page.inner_text("#name") == "v.mp4"
        assert "world #fyp" in b.page.inner_text("#cap")
        assert not b.exists("#never", timeout=300)
        b.goto  # noqa
        b.page.set_content(CAPTCHA)
        assert b.blocker_reason() is not None


def test_hidden_first_match_and_iframe(tmp_path):
    html = """<html><body>
    <button class="go" style="display:none">Go</button><button class="go" id="vis">Go</button>
    <iframe srcdoc="<button id='inner' onclick=&quot;this.innerText='clicked'&quot;>in</button>"></iframe>
    <button id="later" disabled>Later</button>
    <script>setTimeout(()=>document.getElementById('later').disabled=false, 400)</script>
    </body></html>"""
    (tmp_path / "h.html").write_text(html, encoding="utf-8")
    pace = Pace(action_delay=(0, 0))
    with Browser(tmp_path / "profile", channel=None, headless=True, logs=tmp_path / "logs", pace=pace) as b:
        b.goto((tmp_path / "h.html").as_uri())
        assert b.find("button.go").get_attribute("id") == "vis"
        b.click("iframe >>> #inner")
        assert b.find("iframe >>> #inner").inner_text() == "clicked"
        b.wait_enabled("#later", timeout=5000)


def test_hidden_challenge_frame_is_not_a_blocker(tmp_path):
    hidden = '<html><body><p>ok</p><iframe src="https://example.com/cdn-cgi/challenge-platform/x" style="width:0;height:0;border:0"></iframe></body></html>'
    shown = '<html><body><iframe src="https://example.com/cdn-cgi/challenge-platform/x" width="300" height="80"></iframe></body></html>'
    with Browser(tmp_path / "p", channel=None, headless=True, logs=tmp_path / "logs") as b:
        b.page.set_content(hidden)
        assert b.blocker_reason() is None
        b.page.set_content(shown)
        assert b.blocker_reason() is not None
