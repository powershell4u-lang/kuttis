"""Hand a rendered video to Make.com for Facebook publishing.

    python -m kids.handoff package build/KID001          # writes build/KID001/publish.json
    python -m kids.handoff notify  build/KID001 <video_url>

`package` builds the payload Make needs (title, caption + hashtags, queue id).
`notify` POSTs it, plus the public video URL, to the Make webhook in env MAKE_PUBLISH_WEBHOOK_URL.
The webhook URL is a secret: anyone holding it can ask Make to publish.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen

from .config import load_json, write_json
from .publish import description


def package(build_dir: Path) -> dict:
    sb = load_json(build_dir / "storyboard.json")
    report = load_json(build_dir / "report.json")
    if not report.get("passed"):
        raise RuntimeError("Video verification did not pass; not handing over for publishing.")
    payload = {
        "queue_id": sb["queue_id"],
        "title": sb["title"],
        "description": description(sb),
        "duration_seconds": report["duration_seconds"],
        "width": report["width"], "height": report["height"],
    }
    write_json(build_dir / "publish.json", payload)
    return payload


def notify(build_dir: Path, video_url: str):
    url = os.environ.get("MAKE_PUBLISH_WEBHOOK_URL")
    if not url:
        raise RuntimeError("MAKE_PUBLISH_WEBHOOK_URL is not set.")
    payload = {**load_json(build_dir / "publish.json"), "video_url": video_url,
               "github_run_id": os.environ.get("GITHUB_RUN_ID", "")}
    req = Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                  headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    with urlopen(req, timeout=60) as r:
        body = r.read().decode("utf-8", "replace")[:200]
        print(f"Make webhook responded {r.status}: {body}")
        if r.status >= 300:
            raise RuntimeError("Make webhook rejected the request.")


def main(argv=None):
    a = argv or sys.argv[1:]
    if len(a) >= 2 and a[0] == "package":
        print(json.dumps(package(Path(a[1])), ensure_ascii=False, indent=2))
        return 0
    if len(a) >= 3 and a[0] == "notify":
        notify(Path(a[1]), a[2])
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
