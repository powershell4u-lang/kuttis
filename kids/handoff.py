"""Hand a rendered video to Make.com for Facebook publishing and record Make's answer.

    python -m kids.handoff package build/KID001          # writes build/KID001/publish.json
    python -m kids.handoff notify  build/KID001 <video_url> [--no-push]

`notify` POSTs the payload and the public video URL to the Make webhook (env MAKE_PUBLISH_WEBHOOK_URL)
and waits for the scenario's "Webhook response" (Make allows up to 180 s). Expected replies:
    {"status": "published", "video_id": "1234567890"}
    {"status": "failed", "error": "..."}
On a JSON reply the result is recorded at once (receipt + queue -> published / failed).
If Make only answers "Accepted" (no response module, or slower than 180 s) the entry stays
verification_pending for a manual check, so a video is never posted twice.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .config import load_json, write_json
from .publish import description

MAKE_TIMEOUT = 200  # seconds; Make's own response limit is 180 s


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


def parse_reply(status_code: int, body: str) -> dict:
    """Interpret Make's reply. Returns {"status": published|failed|unknown, ...}."""
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        return {"status": "unknown", "detail": (body or "")[:200], "http": status_code}
    if not isinstance(data, dict):
        return {"status": "unknown", "detail": str(data)[:200], "http": status_code}
    status = str(data.get("status", "")).strip().lower()
    vid = str(data.get("video_id") or data.get("id") or "").strip()
    if status == "published" and re.fullmatch(r"[0-9_]+", vid):
        return {"status": "published", "video_id": vid, "reel_url": data.get("reel_url") or ""}
    if status == "failed":
        return {"status": "failed", "detail": str(data.get("error", ""))[:300]}
    return {"status": "unknown", "detail": json.dumps(data, ensure_ascii=False)[:200], "http": status_code}


def notify(build_dir: Path, video_url: str, push: bool = True) -> dict:
    url = os.environ.get("MAKE_PUBLISH_WEBHOOK_URL")
    if not url:
        raise RuntimeError("MAKE_PUBLISH_WEBHOOK_URL is not set.")
    from datetime import datetime, timezone
    # sent_at lets the Make scenario drop stale replays (filter: sent_at later than now - 15 min)
    payload = {**load_json(build_dir / "publish.json"), "video_url": video_url,
               "github_run_id": os.environ.get("GITHUB_RUN_ID", ""),
               "sent_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    req = Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                  headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    try:
        with urlopen(req, timeout=MAKE_TIMEOUT) as r:
            code, body = r.status, r.read().decode("utf-8", "replace")
    except HTTPError as e:              # Make returns 500 "Scenario failed to complete." on errors
        code, body = e.code, e.read().decode("utf-8", "replace")
    print(f"Make replied HTTP {code}: {body[:300]}")
    result = parse_reply(code, body)
    qid = payload["queue_id"]
    if result["status"] in ("published", "failed"):
        from .queue import confirm_external
        confirm_external(qid, result["status"], result.get("video_id", ""), result.get("reel_url", ""),
                         source="make", push=push)
    else:
        print(f"No usable result from Make; {qid} stays verification_pending. Check the Page, then run "
              f"'Kids - Confirm Facebook Publish'.")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(f"- Make result for {qid}: {result['status']} {result.get('video_id', '')}\n")
    if result["status"] == "failed":
        raise RuntimeError(f"Make reported a publishing failure: {result.get('detail')}")
    return result


def main(argv=None):
    a = argv or sys.argv[1:]
    if len(a) >= 2 and a[0] == "package":
        print(json.dumps(package(Path(a[1])), ensure_ascii=False, indent=2))
        return 0
    if len(a) >= 3 and a[0] == "notify":
        notify(Path(a[1]), a[2], push="--no-push" not in a)
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
