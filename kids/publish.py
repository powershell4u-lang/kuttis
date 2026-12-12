"""Facebook Reel publisher for the കുഞ്ഞുങ്ങൾക്കായി Page.

Disabled by default. It runs only when ALL of these hold:
  1. config/kids_config.json -> facebook.enabled is true
  2. env KIDS_PUBLISH_ENABLED == "true" (GitHub repository variable)
  3. env KIDS_FACEBOOK_PAGE_ID and KIDS_FACEBOOK_PAGE_ACCESS_TOKEN are set (separate secrets,
     never the PowerShell Academy ones)
  4. the token's /me id equals KIDS_FACEBOOK_PAGE_ID
  5. no publishing receipt exists for the queue id on origin/main

Flow is the proven 3-phase Reels upload from magix-video-engine (start, upload, finish), plus status
polling. Each stage writes a receipt that is committed immediately, so a crash after upload can never
lead to a second publication. Fixes over the original: the caption is capped at Facebook's limit,
title comes from storyboard.title, the receipt never contains the token, and a dry-run mode exists.

    python -m kids.publish build/KID001 [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from .config import ROOT, load_config, load_json, write_json
from .queue import commit_and_push, receipt_path, remote_receipt

RESULT_FILE = ROOT / "facebook_publish_result.json"


class Publisher:
    def __init__(self, page_id, token, api_version):
        self.page_id, self.token = page_id, token
        self.graph = f"https://graph.facebook.com/{api_version}"

    def req(self, url, method="GET", data=None, headers=None, timeout=60):
        try:
            with urlopen(Request(url, data=data, headers=headers or {}, method=method), timeout=timeout) as r:
                return json.load(r)
        except HTTPError as e:
            try:
                err = json.loads(e.read()).get("error", {})
            except Exception:
                err = {}
            raise RuntimeError(f"Facebook HTTP {e.code}; code={err.get('code')} subcode={err.get('error_subcode')} msg={err.get('message')}") from None
        except URLError:
            raise RuntimeError("Facebook network error") from None

    def get(self, ep, params):
        return self.req(f"{self.graph}/{ep}?{urlencode(params)}", headers={"Authorization": f"Bearer {self.token}"})

    def post(self, ep, params):
        return self.req(f"{self.graph}/{ep}", "POST", urlencode(params).encode(),
                        {"Authorization": f"Bearer {self.token}", "Content-Type": "application/x-www-form-urlencoded"})


def save(result: dict, push: bool):
    write_json(RESULT_FILE, result)
    write_json(receipt_path(result["queue_id"]), result)
    if push:
        commit_and_push([receipt_path(result["queue_id"])], f"Facebook receipt: {result['queue_id']} - {result['status']}")


def description(sb: dict) -> str:
    fb = sb["facebook"]
    text = fb["caption"].strip() + "\n\n" + " ".join(fb["hashtags"])
    return text[:2200]


def publish(build_dir: Path, dry_run: bool = False, push: bool = True):
    cfg = load_config()["facebook"]
    sb = load_json(build_dir / "storyboard.json")
    video = build_dir / "final.mp4"
    report = load_json(build_dir / "report.json")
    qid = sb["queue_id"]
    if not report.get("passed"):
        raise RuntimeError("Video verification did not pass; refusing to publish.")
    if not video.is_file():
        raise RuntimeError("final.mp4 missing")
    if dry_run:
        print(json.dumps({"queue_id": qid, "title": sb["title"], "description": description(sb),
                          "size_mb": round(video.stat().st_size / 1048576, 2)}, ensure_ascii=False, indent=2))
        print("DRY RUN: nothing sent to Facebook.")
        return
    if not cfg.get("enabled") or os.environ.get("KIDS_PUBLISH_ENABLED") != "true":
        raise RuntimeError("Publishing is disabled (config facebook.enabled and KIDS_PUBLISH_ENABLED must both be true).")
    page_id = os.environ.get(cfg["page_id_secret"])
    token = os.environ.get(cfg["token_secret"])
    if not page_id or not token:
        raise RuntimeError("Kids Facebook credentials are not configured.")
    if RESULT_FILE.exists():
        raise RuntimeError("A local publishing result exists; inspect it before retrying.")
    existing = remote_receipt(qid) if push else (load_json(receipt_path(qid)) if receipt_path(qid).exists() else None)
    if existing:
        raise RuntimeError(f"Receipt exists for {qid} (status {existing.get('status')}); publishing blocked.")

    fb = Publisher(page_id, token, cfg["api_version"])
    me = fb.get("me", {"fields": "id,name"})
    if str(me.get("id")) != str(page_id):
        raise RuntimeError("Token does not belong to the configured Kids Page.")
    print(f"Destination Page: {me.get('name')}")

    start = fb.post("me/video_reels", {"upload_phase": "start"})
    vid, url = start.get("video_id"), start.get("upload_url")
    if not vid or not url or urlparse(url).scheme != "https" or urlparse(url).hostname != "rupload.facebook.com":
        raise RuntimeError("Reel upload initialisation failed.")
    result = {"queue_id": qid, "title": sb["title"], "video_id": vid, "status": "initialized", "page_id": page_id}
    save(result, push)

    up = fb.req(url, "POST", video.read_bytes(), {"Authorization": f"OAuth {token}", "offset": "0",
                                                 "file_size": str(video.stat().st_size), "Content-Type": "application/octet-stream"}, timeout=300)
    if up.get("success") is not True:
        raise RuntimeError("Video upload failed.")
    result["status"] = "uploaded"
    save(result, push)

    result["status"] = "publishing_requested"
    save(result, push)
    fin = fb.post("me/video_reels", {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                                     "title": sb["title"], "description": description(sb)})
    if fin.get("success") is not True:
        raise RuntimeError("Publish request failed.")
    result.update(status="processing", post_id=fin.get("post_id"))
    save(result, push)

    for n in range(30):
        st = fb.get(vid, {"fields": "status"}).get("status", {})
        pub = st.get("publishing_phase", {}).get("publish_status", "")
        print(f"poll {n + 1}: video={st.get('video_status')} publish={pub}")
        if pub == "published":
            result.update(status="published", reel_url=f"https://www.facebook.com/reel/{vid}")
            save(result, push)
            print("Published:", result["reel_url"])
            return
        if st.get("video_status") in ("error", "upload_failed", "expired") or pub == "error":
            result["status"] = "failed"
            save(result, push)
            raise RuntimeError("Facebook reported a failure.")
        time.sleep(10)
    result["status"] = "verification_pending"
    save(result, push)
    raise RuntimeError("Publication not confirmed in time; verify on Facebook.")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("build_dir")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-push", action="store_true")
    a = ap.parse_args(argv)
    try:
        publish(Path(a.build_dir), a.dry_run, not a.no_push)
    except Exception as e:
        print("PUBLISHING ERROR:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
