"""Persistent publishing queue: pending -> processing -> rendered -> published.

Ported from magix-video-engine update_queue.py / recover_queue.py, with fixes:
  * The queue item is located by queue_id passed explicitly (or via storyboard), not only storyboard.json in cwd.
  * `failed -> pending` retry is blocked when a Facebook receipt exists (original allowed a retry to re-publish).
  * `processing` reservation rejects items that have a receipt or a duplicate dedupe_key already published.
  * Recovery never downgrades `verification_pending`/`published`, and keeps the attempt history.
  * Writes are atomic (tmp + replace), and every git push retries with rebase on non-fast-forward
    (the original pushed once and failed if another run had pushed in between).

CLI:
  python -m kids.queue next                       # print first pending item as JSON (Make.com/CI)
  python -m kids.queue set <queue_id> <status>    # transition
  python -m kids.queue recover <queue_id>         # after a failed run (CI, uses origin/main)
  python -m kids.queue check                      # integrity check (unique ids/topics, valid states)
  python -m kids.queue confirm <id> published <facebook_video_id> [url]   # outcome from Make.com
  python -m kids.queue confirm <id> failed
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .config import QUEUE_FILE, RECEIPT_DIR, ROOT, load_json, write_json

STATUSES = {"pending", "processing", "rendered", "published", "failed", "verification_pending"}
TRANSITIONS = {
    "pending": {"processing"},
    "processing": {"rendered", "failed"},
    "rendered": {"published", "failed", "verification_pending"},
    "verification_pending": {"published", "failed"},
    "failed": {"pending"},
    "published": set(),
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def receipt_path(queue_id: str) -> Path:
    return RECEIPT_DIR / f"{queue_id}.json"


def load_queue(path: Path = QUEUE_FILE) -> dict:
    return load_json(path)


def find(queue: dict, queue_id: str) -> dict:
    hits = [i for i in queue["queue"] if i["id"] == queue_id]
    if len(hits) != 1:
        raise RuntimeError(f"Expected exactly one queue entry for {queue_id}, found {len(hits)}")
    return hits[0]


def check_integrity(queue: dict) -> list:
    problems, ids, keys = [], set(), {}
    for i in queue["queue"]:
        if i["id"] in ids:
            problems.append(f"duplicate id {i['id']}")
        ids.add(i["id"])
        if i.get("status") not in STATUSES:
            problems.append(f"{i['id']}: invalid status {i.get('status')}")
        k = i.get("dedupe_key")
        if k in keys:
            problems.append(f"{i['id']}: duplicate topic of {keys[k]}")
        keys[k] = i["id"]
        if i.get("status") == "published" and not i.get("facebook_video_id"):
            problems.append(f"{i['id']}: published without facebook_video_id")
    return problems


def transition(queue: dict, queue_id: str, new: str, result: dict | None = None) -> bool:
    """Apply a transition in memory. Returns False when already in the requested state."""
    if new not in TRANSITIONS:
        raise ValueError(f"Invalid status {new}")
    item = find(queue, queue_id)
    old = item["status"]
    if old == new:
        return False
    if new not in TRANSITIONS[old]:
        raise RuntimeError(f"Invalid transition {queue_id}: {old} -> {new}")
    ts = now()
    if new == "processing":
        if receipt_path(queue_id).exists():
            raise RuntimeError(f"{queue_id} has a Facebook receipt; refusing to reprocess.")
        dup = [i for i in queue["queue"] if i is not item and i.get("dedupe_key") == item.get("dedupe_key")
               and i["status"] in ("published", "verification_pending", "processing", "rendered")]
        if dup:
            raise RuntimeError(f"{queue_id} duplicates {dup[0]['id']} ({dup[0]['status']}).")
        item["processing_started_at"] = ts
        item["github_run_id"] = os.environ.get("GITHUB_RUN_ID", "local")
        item["attempts"] = item.get("attempts", 0) + 1
    elif new == "pending":
        if receipt_path(queue_id).exists():
            raise RuntimeError(f"{queue_id} has a Facebook receipt; verify on Facebook instead of retrying.")
        item.pop("recovery_reason", None)
    elif new == "rendered":
        item["rendered_at"] = ts
    elif new == "failed":
        item["failed_at"] = ts
    elif new == "verification_pending":
        item["verification_pending_at"] = ts
    elif new == "published":
        if not result or result.get("queue_id") != queue_id or result.get("status") != "published" or not result.get("video_id"):
            raise RuntimeError("Confirmed Facebook publishing result is required to mark published.")
        item["facebook_video_id"] = result["video_id"]
        item["facebook_reel_url"] = result.get("reel_url")
        item["published_at"] = ts
    item.setdefault("history", []).append({"at": ts, "from": old, "to": new, "run": os.environ.get("GITHUB_RUN_ID", "local")})
    item["status"] = new
    item["updated_at"] = ts
    return True


# ---- git helpers (CI) ---------------------------------------------------
def git(*args, check=True) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def commit_and_push(paths: list, message: str, branch: str = "main", attempts: int = 4):
    git("add", *[str(p) for p in paths])
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        print("No changes to commit.")
        return
    git("commit", "-m", message)
    for n in range(attempts):
        r = subprocess.run(["git", "push", "origin", f"HEAD:{branch}"], cwd=ROOT, capture_output=True, text=True)
        if r.returncode == 0:
            print(f"Pushed: {message}")
            return
        print(f"Push rejected (attempt {n + 1}); rebasing on origin/{branch}")
        git("pull", "--rebase", "origin", branch)
        time.sleep(2 + n * 3)
    raise RuntimeError("Could not push queue update.")


def remote_queue(branch="main") -> dict:
    git("fetch", "origin", branch)
    return json.loads(git("show", f"origin/{branch}:publishing_queue.json"))


def remote_receipt(queue_id, branch="main"):
    p = f"publishing_receipts/{queue_id}.json"
    if git("ls-tree", "-r", "--name-only", f"origin/{branch}", "--", p).strip():
        return json.loads(git("show", f"origin/{branch}:{p}"))
    return None


def recover(queue_id: str, push: bool = True) -> str:
    """Called when a CI run fails. Decides failed vs verification_pending vs published from receipts."""
    queue = remote_queue() if push else load_queue()
    item = find(queue, queue_id)
    run = os.environ.get("GITHUB_RUN_ID", "local")
    print(f"Recovering {queue_id}: status={item['status']}")
    if item["status"] in ("published", "pending", "failed"):
        print("No recovery needed.")
        return item["status"]
    if str(item.get("github_run_id")) != str(run):
        print("Entry belongs to another run; leaving it.")
        return item["status"]
    receipt = remote_receipt(queue_id) if push else (load_json(receipt_path(queue_id)) if receipt_path(queue_id).exists() else None)
    local = ROOT / "facebook_publish_result.json"
    if local.exists():
        lr = load_json(local)
        if lr.get("queue_id") == queue_id and (not receipt or receipt.get("status") != "published"):
            if receipt and receipt.get("video_id") != lr.get("video_id"):
                raise RuntimeError("Facebook video id mismatch between receipt and local result.")
            receipt = lr
    ts = now()
    if receipt:
        item["facebook_video_id"] = receipt.get("video_id")
        if receipt.get("status") == "published":
            item.update(status="published", published_at=ts, facebook_reel_url=receipt.get("reel_url"))
        else:
            item.update(status="verification_pending", verification_pending_at=ts,
                        recovery_reason="Facebook upload exists. Verify on Facebook before retrying.")
    elif item["status"] == "verification_pending":
        # handed to Make.com (or upload started) without a receipt: Make may still publish it,
        # so never mark it retryable automatically. A person checks the Page first.
        print("Hand-over already happened; leaving verification_pending for manual check.")
        return item["status"]
    else:
        item.update(status="failed", failed_at=ts, recovery_reason="Run failed before any Facebook upload.")
    item["updated_at"] = ts
    item.setdefault("history", []).append({"at": ts, "to": item["status"], "run": run, "recovered": True})
    if push:
        git("checkout", "--detach", "origin/main")
    write_json(QUEUE_FILE, queue)
    paths = [QUEUE_FILE]
    if receipt:
        write_json(receipt_path(queue_id), receipt)
        paths.append(receipt_path(queue_id))
    if push:
        commit_and_push(paths, f"Recover {queue_id}: {item['status']}")
    print(f"Recovered {queue_id} -> {item['status']}")
    return item["status"]


def confirm_external(queue_id: str, status: str, video_id: str = "", url: str = "", source: str = "make",
                     push: bool = True) -> str:
    """Record the outcome reported by an external publisher (Make.com).

    Writes publishing_receipts/<id>.json and moves the queue entry to published or failed.
    A published receipt is final: later confirmations for the same id are rejected.
    """
    if status not in ("published", "failed"):
        raise ValueError("status must be published or failed")
    if status == "published" and not video_id:
        raise ValueError("video_id is required for published")
    if push:
        git("fetch", "origin", "main")
        git("checkout", "--detach", "origin/main")
    queue = load_queue()
    item = find(queue, queue_id)
    rp = receipt_path(queue_id)
    if rp.exists() and load_json(rp).get("status") == "published":
        raise RuntimeError(f"{queue_id} already has a published receipt; refusing to overwrite.")
    receipt = {"queue_id": queue_id, "title": item.get("topic"), "status": status, "video_id": video_id or None,
               "reel_url": url or (f"https://www.facebook.com/reel/{video_id}" if video_id else None),
               "source": source, "confirmed_at": now(), "run": os.environ.get("GITHUB_RUN_ID", "local")}
    if item["status"] == "rendered":
        transition(queue, queue_id, "verification_pending")
    if status == "published":
        transition(queue, queue_id, "published", receipt)
    else:
        transition(queue, queue_id, "failed")
        item["recovery_reason"] = f"{source} reported a publishing failure."
    write_json(QUEUE_FILE, queue)
    write_json(rp, receipt)
    if push:
        commit_and_push([QUEUE_FILE, rp], f"Facebook ({source}) {queue_id}: {status}")
    print(f"{queue_id}: {status} (video {video_id or '-'})")
    return item["status"]


def main(argv=None):
    argv = argv or sys.argv[1:]
    if not argv:
        print(__doc__)
        return 1
    cmd = argv[0]
    if cmd == "next":
        q = load_queue()
        item = next((i for i in q["queue"] if i["status"] == "pending" and not receipt_path(i["id"]).exists()), None)
        print(json.dumps(item, ensure_ascii=False, indent=2) if item else "{}")
        return 0 if item else 3
    if cmd == "check":
        probs = check_integrity(load_queue())
        for p in probs:
            print("PROBLEM:", p)
        print("Queue OK" if not probs else f"{len(probs)} problem(s)")
        return 1 if probs else 0
    if cmd == "set":
        queue_id, status = argv[1], argv[2]
        q = load_queue()
        result = load_json(ROOT / "facebook_publish_result.json") if status == "published" else None
        changed = transition(q, queue_id, status, result)
        if changed:
            write_json(QUEUE_FILE, q)
        print(f"{queue_id}: {'-> ' + status if changed else 'already ' + status}")
        return 0
    if cmd == "recover":
        recover(argv[1], push="--local" not in argv)
        return 0
    if cmd == "confirm":   # confirm <queue_id> <published|failed> [video_id] [url]
        args = [a for a in argv[1:] if a != "--local"]
        confirm_external(args[0], args[1], args[2] if len(args) > 2 else "", args[3] if len(args) > 3 else "",
                         push="--local" not in argv)
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
