import pytest

from tiktok_pipeline.video import MediaError, assert_tiktok_spec, find_visuals, plan_slots


def test_plan_slots():
    assert plan_slots(4, 24.0) == (4, 6.0)
    assert plan_slots(20, 6.0) == (4, 1.5)  # min slot enforced
    with pytest.raises(MediaError):
        plan_slots(0, 10)


def test_find_visuals_orders_images_and_clips(tmp_path):
    (tmp_path / "images/s").mkdir(parents=True)
    (tmp_path / "clips/s").mkdir(parents=True)
    for f in ["images/s/02_b.jpg", "images/s/01_a.PNG", "clips/s/03_c.mp4", "images/s/notes.txt"]:
        (tmp_path / f).write_bytes(b"x")
    assert [p.name for p in find_visuals("s", tmp_path)] == ["01_a.PNG", "02_b.jpg", "03_c.mp4"]


def test_spec_check():
    good = {"codec": "h264", "width": 1080, "height": 1920, "pix_fmt": "yuv420p", "fps": "25/1",
            "has_audio": True, "duration": 20}
    assert_tiktok_spec(good)
    with pytest.raises(MediaError, match="pix_fmt"):
        assert_tiktok_spec(good | {"pix_fmt": "yuv444p"})
