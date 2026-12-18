from tiktok_pipeline.cli import EXIT_USAGE, main


def test_invalid_product_file(tmp_path, capsys):
    bad = tmp_path / "p.json"
    bad.write_text('{"slug": "x"}')
    assert main(["--out", str(tmp_path), "script", str(bad)]) == EXIT_USAGE
    assert "invalid product file" in capsys.readouterr().err


def test_approve_missing(tmp_path, capsys):
    assert main(["--out", str(tmp_path), "approve", "nope"]) == EXIT_USAGE


def test_images_requires_image_model(monkeypatch, capsys):
    monkeypatch.setenv("IMAGE_MODEL", "")
    monkeypatch.setenv("OMNIROUTE_API_KEY", "k")
    assert main(["images", "example-rak-rempah"]) == EXIT_USAGE
    assert "IMAGE_MODEL" in capsys.readouterr().err
