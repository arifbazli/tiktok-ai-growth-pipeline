"""Run the daily-ops shell scripts against throwaway slugs (cleaned up afterwards)."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SLUG = "zz-test-ops"


@pytest.fixture
def cleanup():
    paths = [ROOT / f"products/{SLUG}.json", ROOT / f"input/images/{SLUG}", ROOT / f"input/clips/{SLUG}",
             ROOT / f"output/{SLUG}"]
    yield
    for p in paths:
        shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)


def run(cmd, stdin="", env=None):
    return subprocess.run(cmd, cwd=ROOT, input=stdin, capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


def test_new_product_creates_valid_json(cleanup):
    answers = "\n".join([SLUG, "Bekas Kedap Udara 3 Set", "3 saiz: 500 ml, 1 L, 1.5 L", "Penutup klip 4 sisi", "",
                         "RM29.90", "Penyewa yang simpan makanan kering", "", ""]) + "\n"
    r = run(["bash", "scripts/new_product.sh"], answers)
    assert r.returncode == 0, r.stderr
    data = json.loads((ROOT / f"products/{SLUG}.json").read_text())
    assert data["price"] == 29.9 and len(data["features"]) == 2 and data["lang"] == "ms"
    assert (ROOT / f"input/images/{SLUG}").is_dir()
    again = run(["bash", "scripts/new_product.sh"], answers)
    assert again.returncode != 0 and "already exists" in again.stderr


def test_new_product_rejects_bad_price(cleanup):
    answers = "\n".join([SLUG, "Nama", "fakta", "", "murah", "siapa", "", ""]) + "\n"
    r = run(["bash", "scripts/new_product.sh"], answers)
    assert r.returncode != 0 and not (ROOT / f"products/{SLUG}.json").exists()


def _fake_render(placeholder: bool):
    rel = ROOT / f"output/{SLUG}/release"
    rel.mkdir(parents=True, exist_ok=True)
    (rel / "final.mp4").write_bytes(b"x")
    (rel / "script.json").write_text("{}")
    warn = "> ⚠️ **Rendered with PLACEHOLDER images — do NOT post this video.**\n" if placeholder else ""
    (rel / "post_checklist.md").write_text(f"# x\n{warn}\n## Caption (copy-paste)\n```\nhai\n```\n\n## Before you tap Post\n")


def test_fetch_latest_local_copies_files(cleanup, tmp_path):
    _fake_render(placeholder=False)
    r = run(["bash", "scripts/fetch_latest.sh", "local", SLUG], env={"POST_DIR": str(tmp_path)})
    assert r.returncode == 0, r.stderr
    dest = next(tmp_path.iterdir())
    assert {p.name for p in dest.iterdir()} == {"final.mp4", "post_checklist.md", "script.json"}
    assert "hai" in r.stdout


def test_fetch_latest_refuses_placeholder(cleanup, tmp_path):
    _fake_render(placeholder=True)
    r = run(["bash", "scripts/fetch_latest.sh", "local", SLUG], env={"POST_DIR": str(tmp_path)})
    assert r.returncode == 2 and "PLACEHOLDER" in r.stderr
    assert list(tmp_path.iterdir()) == []


def test_new_topic_requires_sources(tmp_path):
    slug = "zz-test-topic"
    answers = "\n".join([slug, "Susun peti", "tips", "Label bekas | pengalaman sendiri",
                         "tanpa sumber", "Guna 3 zon | pengalaman sendiri", "", "Keluarga kecil", "", ""]) + "\n"
    try:
        r = run(["bash", "scripts/new_topic.sh"], answers)
        assert r.returncode == 0, r.stderr
        data = json.loads((ROOT / f"topics/{slug}.json").read_text())
        assert data["kind"] == "topic" and len(data["facts"]) == 2 and "price" not in data
        assert "add a source" in r.stdout
    finally:
        (ROOT / f"topics/{slug}.json").unlink(missing_ok=True)
        for d in ("images", "clips"):
            shutil.rmtree(ROOT / f"input/{d}/{slug}", ignore_errors=True)
