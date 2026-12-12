"""AI director: turn a queue item into a validated storyboard with Gemini.

    python -m kids.director KID004            # writes storyboards/KID004.json if valid
    python -m kids.director next              # first pending item without a storyboard

Env: GEMINI_API_KEY (Google AI Studio key), optional GEMINI_MODEL (default gemini-3.5-flash-lite).
The model only fills catalog components; the validator decides. Invalid output is sent back with the
validator errors for up to two corrections. If the model says the topic needs illustrations the engine
does not have, the result is {"unsupported": "..."} and no storyboard is written.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .art import PROCEDURAL
from .config import CATALOG_FILE, QUEUE_FILE, ROOT, TEMPLATES_FILE, load_json, write_json
from .validate import validate_storyboard

PROMPT_FILE = ROOT / "prompts" / "gemini_director_prompt.txt"
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-3.5-flash-lite"


class GeminiUnavailable(RuntimeError):
    """Service / configuration problem (bad key, retired model, quota). The topic itself is fine,
    so the run must stop and leave the queue untouched instead of skipping topics."""


class StoryboardRejected(RuntimeError):
    """Gemini answered, but the storyboard still fails validation after corrections."""
ART_FOR_PROMPT = sorted(k for k in PROCEDURAL if not k.startswith("bg_"))


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def storyboard_path(qid: str) -> Path:
    existing = sorted((ROOT / "storyboards").glob(f"{qid}*.json"))
    return existing[0] if existing else ROOT / "storyboards" / f"{qid}.json"


def build_prompt(item: dict) -> str:
    return "\n\n".join([
        PROMPT_FILE.read_text(encoding="utf-8"),
        "==================================================\nAVAILABLE ILLUSTRATIONS (procedural)\n"
        "==================================================\n"
        "Only these illustrations exist: " + ", ".join(ART_FOR_PROMPT) + ".\n"
        "Every asset's \"procedural\" value MUST be one of them, and it must actually depict what the scene "
        "talks about (never use a rabbit to show an elephant). If the topic cannot be shown honestly with "
        "these illustrations, return exactly {\"unsupported\": \"<which illustrations are missing>\"}.",
        "QUEUE ITEM:\n" + json.dumps(item, ensure_ascii=False, indent=2),
        "TEMPLATES:\n" + TEMPLATES_FILE.read_text(encoding="utf-8"),
        "CATALOG:\n" + CATALOG_FILE.read_text(encoding="utf-8"),
    ])


def gemini(prompt: str, key: str, model: str) -> str:
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6}}
    req = Request(API.format(model=model), data=json.dumps(body).encode("utf-8"),
                  headers={"Content-Type": "application/json", "x-goog-api-key": key}, method="POST")
    for attempt in range(4):
        try:
            with urlopen(req, timeout=180) as r:
                data = json.load(r)
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:400]
            if e.code in (429, 500, 503) and attempt < 3:
                print(f"Gemini HTTP {e.code}, retrying: {msg}")
                time.sleep(15 * (attempt + 1))
                continue
            raise GeminiUnavailable(f"Gemini HTTP {e.code} (model {model}): {msg}") from None
        except (KeyError, IndexError):
            # e.g. answer blocked by safety filters: treat as a bad answer for this topic
            raise StoryboardRejected(f"Unexpected Gemini response: {str(data)[:300]}") from None
        except OSError as e:
            if attempt < 3:
                time.sleep(15 * (attempt + 1))
                continue
            raise GeminiUnavailable(f"Gemini network error: {e}") from None
    raise GeminiUnavailable("Gemini unavailable after retries")


def parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    return json.loads(text)


def direct(item: dict, key: str, model: str, attempts: int = 3) -> dict:
    """Returns {"storyboard": dict} or {"unsupported": str} or raises after failed corrections."""
    base = build_prompt(item)
    prompt, last_errors = base, []
    for n in range(1, attempts + 1):
        print(f"Director attempt {n} ({model})")
        try:
            sb = parse_json(gemini(prompt, key, model))
        except json.JSONDecodeError as e:
            last_errors = [f"Output was not valid JSON: {e}"]
        else:
            if isinstance(sb, dict) and "unsupported" in sb:
                return {"unsupported": str(sb["unsupported"])[:300]}
            rep = validate_storyboard(sb)
            unknown = [a.get("procedural") for a in sb.get("assets", []) if a.get("procedural") not in PROCEDURAL]
            last_errors = rep.errors + [f"procedural illustration '{u}' does not exist" for u in unknown]
            if not last_errors:
                for w in rep.warnings:
                    print("WARNING:", w)
                return {"storyboard": sb}
        print("Validation errors:\n  " + "\n  ".join(last_errors[:15]))
        prompt = (base + "\n\nYOUR PREVIOUS ANSWER WAS REJECTED BY THE VALIDATOR. Fix every error and "
                  "return the complete corrected JSON only.\nERRORS:\n- " + "\n- ".join(last_errors[:25]))
    raise StoryboardRejected("Storyboard still invalid after corrections:\n" + "\n".join(last_errors[:25]))


def _skip(qid: str, reason: str, push: bool):
    """Topic cannot be produced now: pending -> processing -> failed with a reason, so the
    pipeline moves on. 'failed' can be set back to 'pending' once illustrations exist."""
    from .queue import commit_and_push, load_queue, transition, git
    if push:
        git("fetch", "origin", "main")
        git("checkout", "-q", "--detach", "origin/main")
    q = load_queue()
    transition(q, qid, "processing")
    transition(q, qid, "failed")
    item = next(i for i in q["queue"] if i["id"] == qid)
    item["recovery_reason"] = reason[:300]
    write_json(QUEUE_FILE, q)
    if push:
        commit_and_push([QUEUE_FILE], f"Skip {qid}: {reason[:60]}")
    print(f"SKIPPED {qid}: {reason}")


def plan(max_topics: int = 5, push: bool = True) -> str | None:
    """Find the next pending topic that can be produced and make sure it has a valid storyboard.
    Returns the storyboard path (relative to the repo) or None."""
    key = os.environ.get("GEMINI_API_KEY")
    model = os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL
    from .queue import commit_and_push
    skipped_without_storyboard: set = set()
    for _ in range(max_topics):
        item = next_item(exclude=skipped_without_storyboard)
        if not item:
            print("No pending topic.")
            return None
        qid = item["id"]
        path = storyboard_path(qid)
        if path.exists():
            rep = validate_storyboard(load_json(path))
            if not rep.errors:
                print(f"{qid}: using existing storyboard {_rel(path)}")
                return _rel(path)
            _skip(qid, "existing storyboard invalid: " + "; ".join(rep.errors[:3]), push)
            continue
        if os.environ.get("KIDS_USE_GEMINI", "").lower() != "true":
            # prepared-storyboard mode (default): never invent a storyboard at publish time
            print(f"{qid}: no prepared storyboard, skipping it today (status stays pending).")
            skipped_without_storyboard.add(qid)
            continue
        if not key:
            raise SystemExit("GEMINI_API_KEY is not set (needed to write storyboards for new topics).")
        try:
            out = direct(item, key, model)
        except GeminiUnavailable as e:
            # configuration/service problem: stop, do NOT mark topics failed
            raise SystemExit(f"Gemini is not usable, stopping without touching the queue.\n{e}")
        except StoryboardRejected as e:
            _skip(qid, f"director failed: {e}", push)
            continue
        if "unsupported" in out:
            _skip(qid, f"needs illustrations: {out['unsupported']}", push)
            continue
        write_json(path, out["storyboard"])
        if push:
            commit_and_push([path], f"Storyboard for {qid} ({item['topic_en']})")
        print(f"{qid}: new storyboard {_rel(path)}")
        return _rel(path)
    print(f"No producible topic within {max_topics} tries.")
    return None


def next_item(exclude=()) -> dict | None:
    for item in load_json(QUEUE_FILE)["queue"]:
        if item["status"] == "pending" and item["id"] not in exclude:
            return item
    return None


def main(argv=None):
    a = argv or sys.argv[1:]
    if not a:
        print(__doc__)
        return 1
    if a[0] == "plan":   # used by the pipeline workflow
        path = plan(push="--no-push" not in a)
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a", encoding="utf-8") as fh:
                fh.write(f"storyboard={path or ''}\n")
        print(f"STORYBOARD={path or ''}")
        return 0
    key = os.environ.get("GEMINI_API_KEY")
    model = os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL
    item = next_item() if a[0] == "next" else next((i for i in load_json(QUEUE_FILE)["queue"] if i["id"] == a[0]), None)
    if not item:
        print("No pending topic.")
        return 3
    path = storyboard_path(item["id"])
    if path.exists():
        print(f"Storyboard exists: {_rel(path)}")
        print(f"STORYBOARD={_rel(path)}")
        return 0
    if not key:
        raise SystemExit("GEMINI_API_KEY is not set.")
    out = direct(item, key, model)
    if "unsupported" in out:
        print(f"UNSUPPORTED={out['unsupported']}")
        return 4
    write_json(path, out["storyboard"])
    print(f"Wrote {_rel(path)}")
    print(f"STORYBOARD={_rel(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
