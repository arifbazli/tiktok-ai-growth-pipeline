from tiktok_pipeline.cli import EXIT_USAGE, main


def test_invalid_product_file(tmp_path, capsys):
    bad = tmp_path / "p.json"
    bad.write_text('{"slug": "x"}')
    assert main(["--out", str(tmp_path), "script", str(bad)]) == EXIT_USAGE
    assert "invalid product file" in capsys.readouterr().err


def test_approve_missing(tmp_path, capsys):
    assert main(["--out", str(tmp_path), "approve", "nope"]) == EXIT_USAGE
