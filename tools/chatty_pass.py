"""One-off wording pass: make praise / question lines chatty ('ആഹാ!! ... കുട്ടികളേ!').

    python tools/chatty_pass.py          # edits storyboards that are not yet posted, rewrites docs/100_DAYS.md

Only 'narration' text is changed (screen text and captions stay). Posted storyboards are skipped.
'കുട്ടികളേ' is added at most so that a video has 4 of them (counting the ones already there).
The storyboards are now the source of truth; tools/build_100_days.py is only the first draft generator.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from kids.config import QUEUE_FILE, load_json  # noqa: E402
from kids.validate import validate_storyboard  # noqa: E402

V = "§V§"          # optional ', കുട്ടികളേ'
LB = r"(?<![\u0D00-\u0D7F])"
RULES = [  # longest / most specific first
    ("ആഹാ, എത്ര നന്നായി എണ്ണി!", f"ആഹാ!! എത്ര നന്നായിട്ടാ എണ്ണിയത്{V}!"),
    ("എത്ര നന്നായി എണ്ണി!", f"ആഹാ!! എത്ര നന്നായിട്ടാ എണ്ണിയത്{V}!"),
    ("ആഹാ, എത്ര നന്നായി പാടി!", f"ആഹാ!! എത്ര നന്നായിട്ടാ പാടിയത്{V}!"),
    ("എത്ര നന്നായി കാര്യങ്ങൾ പഠിച്ചു, മിടുക്കർ!", f"ആഹാ!! എത്ര നന്നായിട്ടാ ഓരോന്നും പഠിച്ചത്{V}!"),
    ("എത്ര നന്നായി!", f"ആഹാ!! എത്ര നന്നായിട്ടുണ്ട്{V}!"),
    ("ആഹാ, മിടുക്കർ!", f"ആഹാ!! എന്തൊരു മിടുക്കരാ നിങ്ങൾ{V}!"),
    ("ശബാഷ്!", f"ശബാഷ്!! മിടുക്കരാ{V}!"),
    ("മിടുക്കർ!", f"എന്തൊരു മിടുക്കരാ{V}!"),
    ("ഇഷ്ടമായോ?", f"ഇഷ്ടമായോ{V}?"),
    ("ഇഷ്ടമാണോ?", f"ഇഷ്ടമാണോ{V}?"),
    ("ഒന്നുകൂടി പറഞ്ഞേ.", "ഒന്നുകൂടി ഉറക്കെ പറഞ്ഞേ!"),
    ("നിങ്ങൾ ശരിയായി പറഞ്ഞോ?", f"ശരിയായി പറഞ്ഞോ{V}?"),
    ("ആലോചിച്ചു നോക്കൂ.", "ഒന്ന് ആലോചിച്ചു നോക്കിക്കേ."),
]
START = re.compile(r"(^|(?<=[.!?] ))നോക്കൂ, ")


def chatty(text: str) -> str:
    # protect already-chatty text so a rule never re-matches its own output
    for old, new in RULES:
        text = re.sub(LB + re.escape(old), lambda m, n=new: n, text)
    return START.sub("ദേ നോക്കിക്കേ, ", text)


def finish(sb: dict):
    """Resolve the optional vocative placeholders, at most 4 'കുട്ടികളേ' per video."""
    existing = sum(s["narration"].count("കുട്ടികളേ") for s in sb["scenes"])
    budget = max(0, 4 - existing)
    for s in sb["scenes"]:
        parts = s["narration"].split(V)
        out = parts[0]
        for p in parts[1:]:
            if budget > 0:
                out += ", കുട്ടികളേ" + p
                budget -= 1
            else:
                out += p
        s["narration"] = out


def main():
    status = {i["id"]: i["status"] for i in load_json(QUEUE_FILE)["queue"]}
    changed = 0
    for p in sorted((ROOT / "storyboards").glob("*.json")):
        sb = json.loads(p.read_text(encoding="utf-8"))
        if status.get(sb["queue_id"]) in ("published", "verification_pending", "processing"):
            continue
        before = [s["narration"] for s in sb["scenes"]]
        for s in sb["scenes"]:
            s["narration"] = chatty(s["narration"])
        finish(sb)
        if before != [s["narration"] for s in sb["scenes"]]:
            rep = validate_storyboard(sb)
            if rep.errors:
                raise SystemExit(f"{sb['queue_id']} became invalid: {rep.errors}")
            p.write_text(json.dumps(sb, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            changed += 1
    # review sheet
    lines = ["# കുഞ്ഞുങ്ങൾക്കായി — 100 days", "",
             "Narration of every day, as spoken (storyboards/ is the source of truth).", ""]
    for item in load_json(QUEUE_FILE)["queue"]:
        sp = next(iter(sorted((ROOT / "storyboards").glob(f"{item['id']}*.json"))), None)
        sb = json.loads(sp.read_text(encoding="utf-8"))
        tag = "  (posted)" if item["status"] == "published" else ""
        lines.append(f"## Day {item['episode']} — {item['id']} — {sb['title']}  ({sb['category']}){tag}")
        lines += [f"- {s['narration']}" for s in sb["scenes"]]
        lines += [f"- *Caption:* {sb['facebook']['caption']}", ""]
    (ROOT / "docs" / "100_DAYS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"updated {changed} storyboards; review sheet rewritten")


if __name__ == "__main__":
    main()
