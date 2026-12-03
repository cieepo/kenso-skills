import datetime as dt

from kenso_kit import ai, media
from kenso_kit.config import load_config
from kenso_kit.pace import Pace, parse_hours


def test_pace_hours():
    p = Pace(active_hours="08:00-23:00", enabled=False)
    assert p.in_active_hours(dt.datetime(2026, 1, 1, 9, 0))
    assert not p.in_active_hours(dt.datetime(2026, 1, 1, 23, 30))
    night = Pace(active_hours="22:00-06:00", enabled=False)
    assert night.in_active_hours(dt.datetime(2026, 1, 1, 2, 0))
    assert not night.in_active_hours(dt.datetime(2026, 1, 1, 12, 0))
    assert parse_hours("always") is None
    assert p.seconds_until_active(dt.datetime(2026, 1, 1, 7, 0)) == 3600


def test_config(tmp_path):
    (tmp_path / "config.yaml").write_text("limits:\n  per_day: 5\npace:\n  job_delay: [1, 2]\n", encoding="utf-8")
    (tmp_path / ".env").write_text("KENSO_TEST_SECRET=abc\n", encoding="utf-8")
    cfg = load_config(tmp_path / "config.yaml")
    assert cfg.get_path("limits.per_day") == 5 and cfg.limits.per_day == 5
    assert cfg.get_path("nope.x", 7) == 7
    import os
    assert os.environ["KENSO_TEST_SECRET"] == "abc"
    assert Pace.from_config(cfg).job_delay == (1.0, 2.0)


def test_extract_json():
    assert ai.extract_json('```json\n[1, 2]\n```') == [1, 2]
    assert ai.extract_json('Sure! {"a": 1} hope it helps') == {"a": 1}


def test_media_image_checks(tmp_path):
    from PIL import Image
    Image.new("RGB", (1200, 800), "red").save(tmp_path / "a.jpg")
    out = media.fit_cover(tmp_path / "a.jpg", tmp_path / "b.png", 1080, 1920)
    assert media.image_size(out) == (1080, 1920)
    assert media.check_image(out, size=(1080, 1920), ratio=(9, 16)) == []
    assert media.check_image(tmp_path / "a.jpg", ratio=(9, 16))
    assert media.output_name("P1", 1, lang="en", size=(1080, 1920)) == "P1_en_01_1080x1920.png"
