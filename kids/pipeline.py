"""End-to-end build for one storyboard.

    python -m kids.pipeline run storyboards/001_alphabet_amma.json
    python -m kids.pipeline <validate|assets|narrate|render|merge|verify|frames> storyboard.json

Everything lands in build/<queue_id>/ (storyboard copy, assets, audio, timeline, media, final mp4).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .config import BUILD_DIR, ROOT, load_config, load_json, write_json
from .images import build_assets
from .narration import build_narration
from .validate import validate_storyboard

FINAL = "final.mp4"


def out_dir_for(sb: dict) -> Path:
    d = BUILD_DIR / sb["queue_id"]
    d.mkdir(parents=True, exist_ok=True)
    return d


def step_validate(sb, args):
    rep = validate_storyboard(sb, check_queue=not args.no_queue)
    for w in rep.warnings:
        print("WARNING:", w)
    for e in rep.errors:
        print("ERROR:", e)
    if rep.errors:
        raise SystemExit(f"Storyboard invalid ({len(rep.errors)} errors).")
    print(f"Storyboard valid: {sb['queue_id']} {sb['title']}")


def step_assets(sb, out):
    write_json(out / "storyboard.json", sb)
    manifest = build_assets(sb, out)
    write_json(out / "assets.json", manifest)


def step_narrate(sb, out):
    build_narration(sb, out)


def step_render(sb, out):
    env = {**os.environ, "KIDS_BUILD_DIR": str(out), "PYTHONPATH": str(ROOT)}
    media = out / "media"
    if media.exists():
        shutil.rmtree(media)
    cmd = [sys.executable, "-m", "manim", "render", "-qh", "--resolution", "1080,1920", "--fps", "30",
           "--disable_caching", "--media_dir", str(media), "-o", "silent.mp4",
           str(ROOT / "kids" / "scene.py"), "KidsVideo"]
    t0 = time.time()
    subprocess.run(cmd, check=True, env=env, cwd=ROOT)
    found = list(media.rglob("silent.mp4"))
    if not found:
        raise SystemExit("Manim did not produce silent.mp4")
    shutil.copyfile(found[0], out / "silent.mp4")
    print(f"Render time: {time.time() - t0:.0f}s")


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def step_merge(sb, out):
    video, audio = out / "silent.mp4", out / "narration.wav"
    info = probe(video)
    vs = next(s for s in info["streams"] if s["codec_type"] == "video")
    vdur = float(info["format"]["duration"])
    copy = vs["codec_name"] == "h264" and vs.get("pix_fmt") == "yuv420p"
    vcodec = ["-c:v", "copy"] if copy else ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(audio),
           "-map", "0:v:0", "-map", "1:a:0", *vcodec,
           "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,apad", "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
           "-t", f"{vdur:.3f}", "-movflags", "+faststart", str(out / FINAL)]
    subprocess.run(cmd, check=True)
    print(f"Merged ({'stream copy' if copy else 're-encode'}): {out / FINAL}")


def step_verify(sb, out) -> dict:
    cfg = load_config()["video"]
    info = probe(out / FINAL)
    vs = next(s for s in info["streams"] if s["codec_type"] == "video")
    au = next(s for s in info["streams"] if s["codec_type"] == "audio")
    num, den = (int(x) for x in vs["avg_frame_rate"].split("/"))
    fps = num / den
    dur = float(info["format"]["duration"])
    timeline = load_json(out / "timeline.json")
    narration = timeline[-1]["end"]
    checks = {
        "resolution_1080x1920": (vs["width"], vs["height"]) == (cfg["width"], cfg["height"]),
        "fps_30": abs(fps - cfg["fps"]) < 0.01,
        "video_h264_yuv420p": vs["codec_name"] == "h264" and vs.get("pix_fmt") == "yuv420p",
        "audio_aac": au["codec_name"] == "aac",
        "duration_in_range": cfg["min_seconds"] <= dur <= cfg["max_seconds"],
        "video_covers_narration": dur + 0.05 >= narration,
        "no_dead_air_tail": dur - narration < 1.5,
        "size_under_100MB": (out / FINAL).stat().st_size < 100 * 1024 * 1024,
    }
    report = {"queue_id": sb["queue_id"], "title": sb["title"], "duration_seconds": round(dur, 2),
              "narration_seconds": round(narration, 2), "width": vs["width"], "height": vs["height"], "fps": round(fps, 3),
              "size_mb": round((out / FINAL).stat().st_size / 1048576, 2), "scenes": len(timeline), "checks": checks,
              "passed": all(checks.values())}
    write_json(out / "report.json", report)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not report["passed"]:
        raise SystemExit("Verification failed.")
    return report


def step_frames(sb, out, every=3.0):
    fdir = out / "frames"
    if fdir.exists():
        shutil.rmtree(fdir)
    fdir.mkdir()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out / FINAL), "-vf", f"fps=1/{every},scale=360:-1",
                    str(fdir / "f_%03d.png")], check=True)
    # contact sheet
    from PIL import Image
    files = sorted(fdir.glob("f_*.png"))
    if files:
        ims = [Image.open(f) for f in files]
        cols = min(8, len(ims))
        rows = (len(ims) + cols - 1) // cols
        w, h = ims[0].size
        sheet = Image.new("RGB", (cols * w, rows * h), "white")
        for i, im in enumerate(ims):
            sheet.paste(im, ((i % cols) * w, (i // cols) * h))
        sheet.save(out / "contact_sheet.png")
        print(f"Contact sheet: {out / 'contact_sheet.png'} ({len(ims)} frames)")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["run", "validate", "assets", "narrate", "render", "merge", "verify", "frames"])
    ap.add_argument("storyboard")
    ap.add_argument("--no-queue", action="store_true", help="skip queue consistency check (local experiments)")
    args = ap.parse_args(argv)
    sb = load_json(Path(args.storyboard))
    out = out_dir_for(sb)
    steps = {
        "validate": lambda: step_validate(sb, args),
        "assets": lambda: step_assets(sb, out),
        "narrate": lambda: step_narrate(sb, out),
        "render": lambda: step_render(sb, out),
        "merge": lambda: step_merge(sb, out),
        "verify": lambda: step_verify(sb, out),
        "frames": lambda: step_frames(sb, out),
    }
    order = ["validate", "assets", "narrate", "render", "merge", "verify", "frames"] if args.step == "run" else [args.step]
    for name in order:
        print(f"\n=== {name} ===", flush=True)
        steps[name]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
