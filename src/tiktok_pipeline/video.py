"""ffmpeg/ffprobe helpers: Ken Burns image clips, phone clips, concat, final mux with burned captions."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

W, H, FPS = 1080, 1920, 25
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
CLIP_EXT = {".mp4", ".mov", ".m4v"}
MIN_SLOT_S = 1.5
FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"  # OFL fonts shipped in repo


class MediaError(RuntimeError):
    pass


def require_tools() -> None:
    missing = [t for t in ("ffmpeg", "ffprobe") if shutil.which(t) is None]
    if missing:
        raise MediaError(f"{', '.join(missing)} not found. Install: "
                         "sudo apt-get install -y --no-install-recommends ffmpeg")


def run(cmd: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout)[-1500:]
        raise MediaError(f"{cmd[0]} failed (exit {proc.returncode}):\n  $ {' '.join(cmd)}\n{tail}")
    return proc.stdout


def probe_duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)]).strip()
    try:
        return float(out)
    except ValueError as e:
        raise MediaError(f"ffprobe could not read duration of {path}: {out!r}") from e


def probe_video(path: Path) -> dict:
    out = run(["ffprobe", "-v", "error", "-show_entries",
               "stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate:format=duration",
               "-of", "json", str(path)])
    data = json.loads(out)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    return {"codec": v.get("codec_name"), "width": v.get("width"), "height": v.get("height"),
            "pix_fmt": v.get("pix_fmt"), "fps": v.get("r_frame_rate"), "has_audio": a is not None,
            "duration": float(data["format"]["duration"])}


def assert_tiktok_spec(info: dict) -> None:
    expected = {"codec": "h264", "width": W, "height": H, "pix_fmt": "yuv420p", "fps": f"{FPS}/1",
                "has_audio": True}
    bad = {k: (info.get(k), v) for k, v in expected.items() if info.get(k) != v}
    if bad:
        raise MediaError(f"output does not match spec (got, expected): {bad}")


def find_visuals(slug: str, input_root: Path) -> list[Path]:
    """input/images/<slug>/* and input/clips/<slug>/*, ordered by filename (prefix 01_, 02_ to control)."""
    files = [p for p in (input_root / "images" / slug).glob("*") if p.suffix.lower() in IMAGE_EXT]
    files += [p for p in (input_root / "clips" / slug).glob("*") if p.suffix.lower() in CLIP_EXT]
    return sorted(files, key=lambda p: p.name.lower())


def plan_slots(n_visuals: int, total_s: float) -> tuple[int, float]:
    """How many visuals to use and seconds each (>= MIN_SLOT_S)."""
    if n_visuals < 1:
        raise MediaError("no visuals")
    use = max(1, min(n_visuals, int(total_s // MIN_SLOT_S)))
    return use, total_s / use


def kenburns(image: Path, out: Path, seconds: float, index: int) -> Path:
    frames = max(1, round(seconds * FPS))
    zoom = f"1+0.12*on/{frames}" if index % 2 == 0 else f"1.12-0.12*on/{frames}"
    vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},setsar=1,"
          f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},"
          "format=yuv420p")
    run(["ffmpeg", "-y", "-v", "error", "-i", str(image), "-vf", vf, "-frames:v", str(frames),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-r", str(FPS), "-an", str(out)])
    return out


def phone_clip(src: Path, out: Path, seconds: float) -> Path:
    vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS},format=yuv420p"
    run(["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(src), "-t", f"{seconds:.3f}",
         "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-an", str(out)])
    return out


def concat(parts: list[Path], out: Path) -> Path:
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])
    return out


def final_mux(video: Path, audio: Path, ass_name: str, out: Path, duration: float, workdir: Path) -> Path:
    """Burn captions (ASS via libass) and add voice. Runs in workdir so the ass path needs no escaping."""
    fonts = workdir / "fonts"
    if not fonts.exists():
        shutil.copytree(FONTS_DIR, fonts)
    run(["ffmpeg", "-y", "-v", "error", "-i", str(video.resolve()), "-i", str(audio.resolve()),
         "-filter_complex", f"[0:v]ass={ass_name}:fontsdir=fonts,format=yuv420p[v]", "-map", "[v]", "-map", "1:a",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", str(FPS), "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-t", f"{duration:.3f}",
         "-movflags", "+faststart", str(out.resolve())], cwd=workdir)
    shutil.rmtree(fonts, ignore_errors=True)
    return out


def make_placeholders(folder: Path, n: int = 3) -> list[Path]:
    """Rights-free test images generated by ffmpeg (never real product photos)."""
    folder.mkdir(parents=True, exist_ok=True)
    sources = ["testsrc2=s=1200x900", "smptehdbars=s=1280x720", "mandelbrot=s=900x1200"]
    paths = []
    for i in range(n):
        p = folder / f"{i + 1:02d}_placeholder.png"
        run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", sources[i % len(sources)],
             "-frames:v", "1", str(p)])
        paths.append(p)
    return paths
