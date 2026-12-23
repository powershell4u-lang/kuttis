"""Storyboard validator. Run before any asset, audio or render work.

    python -m kids.validate storyboards/001_alphabet_amma.json [--no-queue]

Checks: schema fields, catalog field types, template sequence, asset references,
stage state (who is on screen), sync tokens, Malayalam content, caption/hashtags,
queue consistency and blocked words. Exit code 1 on any error.
"""
from __future__ import annotations

import argparse
import re
import sys
from functools import lru_cache
from pathlib import Path

from .config import CATALOG_FILE, QUEUE_FILE, TEMPLATES_FILE, load_json
SHARED_ASSETS = ["bg_meadow_sky", "bg_hills_far", "bg_hills_near", "bg_forest_far", "bg_forest_near",
                 "bg_pastel", "sun", "cloud", "star_badge", "heart"]

BACKGROUNDS = {"meadow", "forest", "pastel"}
MOODS = {"happy", "sleepy", "sad", "surprised"}
CATEGORIES = {
    "malayalam_story", "moral_story", "malayalam_alphabet", "english_alphabet", "numbers_counting",
    "fruits_vegetables", "animals_birds", "colors_shapes", "good_habits", "general_knowledge",
    "quiz", "rhyme", "english_vocabulary",
}
# Content that does not belong in a children's channel (small, extend as needed).
BLOCKED = [
    "കൊല്ല", "രക്തം", "പ്രേത", "ഭൂത", "ചെകുത്താൻ", "ചാവ", "മദ്യം", "തോക്ക്", "ആത്മഹത്യ",
    "kill", "blood", "ghost", "gun", "die", "dead", "alcohol", "hate", "stupid",
]
MALAYALAM = re.compile(r"[\u0D00-\u0D7F]")
# House style chosen by the page owner: (pattern, instruction for the director)
STYLE_RULES = [
    (re.compile(r"(?<!കേ)ട്ടോ"), "write 'കേട്ടോ' as a separate word (e.g. 'കാണാം കേട്ടോ'), never 'ട്ടോ'"),
    (re.compile(r"ശഭാഷ്"), "spell it 'ശബാഷ്', not 'ശഭാഷ്'"),
    (re.compile(r"എത്ര ഭംഗി"), "say 'ആഹാ!! എന്തൊരു ഭംഗിയാ, അല്ലേ കുട്ടികളേ?' instead of 'എത്ര ഭംഗി'"),
    (re.compile(r"അമ്മൂമ്മ"), "do not mention അമ്മൂമ്മ in the narration"),
    (re.compile(r"(?<![\u0D00-\u0D7F])വരൂ(?![\u0D00-\u0D7F])"), "use 'വാ' instead of the formal 'വരൂ'"),
]
URL = re.compile(r"https?://|www\.", re.I)
ASSET_ID = re.compile(r"^[a-z][a-z0-9_]{1,30}$")
ALLOWED_KINDS = {"character", "object", "prop"}


@lru_cache(maxsize=1)
def _catalog():
    return load_json(CATALOG_FILE)


@lru_cache(maxsize=1)
def _templates():
    return load_json(TEMPLATES_FILE)


@lru_cache(maxsize=1)
def _procedural_names() -> set:
    """Names of the built-in illustrations (needs Pillow/numpy; skipped if unavailable)."""
    try:
        from .art import PROCEDURAL
        return set(PROCEDURAL)
    except Exception:
        return set()


def _foreign_script(text: str, allow_latin: bool) -> str | None:
    """Describe disallowed letters: any script other than Malayalam, or Latin words outside English
    lessons (e.g. a stray 'güzel'). Digits, punctuation and emoji are fine."""
    import unicodedata as ud
    latin_words = re.findall(r"[A-Za-zÀ-ɏ]+", text)
    for ch in text:
        if not ch.isalpha() or MALAYALAM.match(ch):
            continue
        name = ud.name(ch, "")
        if "LATIN" in name:
            continue
        return f"non-Malayalam letters ({name.split(' ')[0].title()} script: '{ch}')"
    if latin_words and not allow_latin:
        return f"Latin-script words {latin_words[:3]}"
    return None


def _subject_mismatch(asset: dict, proc: str) -> str | None:
    """A character/object must be shown by an illustration of the same thing. The asset id or its
    image prompt has to name the illustration's subject (e.g. 'mango'); decorative props are free."""
    try:
        from .art import DECORATIVE, SUBJECTS
    except Exception:
        return None
    if asset.get("kind") == "prop" and proc in DECORATIVE:
        return None
    words = SUBJECTS.get(proc)
    if not words:
        return None
    text = (str(asset.get("id", "")) + " " + str(asset.get("prompt", ""))).lower()
    if any(w.lower() in text for w in words):
        return None
    return (f"asset '{asset.get('id')}': illustration '{proc}' shows {words[0]}, but the asset describes "
            f"something else ('{str(asset.get('prompt', ''))[:60]}'). If no illustration shows this subject, "
            f"return {{\"unsupported\": \"missing illustration\"}} instead.")


class Report:
    def __init__(self):
        self.errors, self.warnings = [], []

    def error(self, m):
        self.errors.append(m)

    def warn(self, m):
        self.warnings.append(m)


# ---- field type checking ---------------------------------------------
def check_value(spec, value, label, ctx, rep: Report):
    if isinstance(spec, dict):
        if "list" in spec:
            if not isinstance(value, list):
                return rep.error(f"{label}: expected a list")
            if not spec.get("min", 0) <= len(value) <= spec.get("max", 99):
                rep.error(f"{label}: needs {spec.get('min', 0)}-{spec.get('max', 99)} items, got {len(value)}")
            for i, item in enumerate(value):
                check_value(spec["list"], item, f"{label}[{i}]", ctx, rep)
            return
        if "object" in spec:
            if not isinstance(value, dict):
                return rep.error(f"{label}: expected an object")
            for k, sub in spec["object"].items():
                optional = sub.endswith("?")
                sub = sub.rstrip("?")
                if k not in value:
                    if not optional:
                        rep.error(f"{label}: missing '{k}'")
                    continue
                check_value(sub, value[k], f"{label}.{k}", ctx, rep)
            for k in value:
                if k not in spec["object"]:
                    rep.error(f"{label}: unknown field '{k}'")
            return
    kind, _, arg = spec.partition(":")
    if kind == "str":
        if not isinstance(value, str) or not value.strip():
            rep.error(f"{label}: must be a non-empty string")
    elif kind == "text":
        n = int(arg)
        if not isinstance(value, str) or not value.strip():
            rep.error(f"{label}: must be non-empty text")
        else:
            if len(value) > n:
                rep.error(f"{label}: {len(value)} characters exceeds on-screen limit {n}")
            if URL.search(value):
                rep.error(f"{label}: URLs are not allowed on screen")
            ctx["screen_text"].append((label, value))
    elif kind == "int":
        lo, hi = (int(x) for x in arg.split("-"))
        if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
            rep.error(f"{label}: must be an integer {lo}-{hi}")
    elif kind == "float":
        m = re.match(r"(-?[\d.]+)-(-?[\d.]+)$", arg)
        lo, hi = float(m.group(1)), float(m.group(2))
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
            rep.error(f"{label}: must be a number {lo}..{hi}")
    elif kind == "bool":
        if not isinstance(value, bool):
            rep.error(f"{label}: must be true/false")
    elif kind == "enum":
        if value not in arg.split("|"):
            rep.error(f"{label}: '{value}' not in {arg}")
    elif kind == "background":
        if value not in BACKGROUNDS:
            rep.error(f"{label}: '{value}' not in {sorted(BACKGROUNDS)}")
    elif kind == "color":
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            rep.error(f"{label}: must be #RRGGBB")
    elif kind == "asset":
        base = value.split(":")[0] if isinstance(value, str) else None
        if base not in ctx["assets"]:
            rep.error(f"{label}: unknown asset '{value}' (declare it in storyboard.assets)")
        elif ":" in value and value.split(":")[1] not in ctx["assets"][base].get("variants", []):
            rep.error(f"{label}: asset '{base}' has no variant '{value.split(':')[1]}'")
    else:
        rep.error(f"{label}: unknown field type '{spec}' in catalog")


def validate_scene_fields(scene, idx, ctx, rep):
    cat = _catalog()
    stype = scene.get("type")
    label = f"scene[{idx}] ({scene.get('id')}/{stype})"
    comp = cat["components"].get(stype)
    if comp is None:
        rep.error(f"{label}: unsupported type '{stype}'")
        return
    for f in cat["common_required_fields"]:
        if f not in scene:
            rep.error(f"{label}: missing '{f}'")
    allowed = set(cat["common_required_fields"]) | set(cat["common_optional_fields"]) | set(comp["required"]) | set(comp["optional"])
    for k in scene:
        if k not in allowed:
            rep.error(f"{label}: unknown field '{k}' for {stype}")
    for k, spec in comp["required"].items():
        if k not in scene:
            rep.error(f"{label}: missing required '{k}'")
        else:
            check_value(spec, scene[k], f"{label}.{k}", ctx, rep)
    for k, spec in {**comp["optional"], **cat["common_optional_fields"]}.items():
        if k in scene:
            check_value(spec, scene[k], f"{label}.{k}", ctx, rep)
    narr = scene.get("narration")
    if not isinstance(narr, str) or not narr.strip():
        rep.error(f"{label}: empty narration")
        return
    ctx["words"] += len(narr.split())
    if len(narr.split()) > 40:
        rep.warn(f"{label}: narration has {len(narr.split())} words; long scenes drag for children")
    if re.search(r"[<>{}\[\]]|\bpause\b|SSML", narr):
        rep.error(f"{label}: narration contains markup or directions")
    if stype == "emotion_reveal" and isinstance(scene.get("asset"), str):
        base = scene["asset"].split(":")[0]
        if base in ctx["assets"] and scene.get("emotion") not in ctx["assets"][base].get("variants", []):
            rep.error(f"{label}: asset '{base}' must declare variant '{scene.get('emotion')}'")
    if "positions" in scene and len(scene["positions"]) != len(scene.get("characters", [])):
        rep.error(f"{label}: positions must have one entry per character")
    if stype == "object_counting" and "sync" in scene and len(scene["sync"]) != scene.get("count"):
        rep.error(f"{label}: sync must list exactly {scene.get('count')} spoken number words")


def validate_stage(scenes, rep):
    """Characters can only move/speak/emote when they are on stage."""
    stage: set = set()
    for i, s in enumerate(scenes):
        t, label = s.get("type"), f"scene[{i}] ({s.get('id')})"
        if t in ("story_intro", "story_scene"):
            stage = {c.split(":")[0] for c in s.get("characters", []) if isinstance(c, str)}
        elif t == "character_enter":
            stage.add(str(s.get("asset", "")).split(":")[0])
        elif t in ("character_move", "character_dialogue", "emotion_reveal"):
            a = str(s.get("asset", "")).split(":")[0]
            if a not in stage:
                rep.error(f"{label}: '{a}' is not on stage (use story_intro/story_scene/character_enter first)")


def validate_sequence(scenes, template, rep):
    seq = template["sequence"]
    types = tuple(s.get("type") for s in scenes)

    @lru_cache(maxsize=None)
    def match(ri, si):
        if ri == len(seq):
            return si == len(types)
        role = seq[ri]
        lo = 1 if role.get("required") else 0
        for n in range(lo, role.get("max_repeats", 1) + 1):
            end = si + n
            if end <= len(types) and all(t in role["allowed_types"] for t in types[si:end]) and match(ri + 1, end):
                return True
        return False

    if not match(0, 0):
        rep.error("scene sequence does not match template '%s': %s" % (template["name"], " -> ".join(map(str, types))))


def validate_storyboard(sb: dict, check_queue: bool = True, queue_file: Path = QUEUE_FILE) -> Report:
    rep = Report()
    ctx = {"assets": {k: {"variants": []} for k in SHARED_ASSETS}, "screen_text": [], "words": 0}
    for f in ("queue_id", "category", "episode", "title", "topic", "learning_objective", "template",
              "characters", "assets", "scenes", "facebook"):
        if f not in sb:
            rep.error(f"missing top-level field '{f}'")
    if rep.errors:
        return rep
    if sb["category"] not in CATEGORIES:
        rep.error(f"unknown category '{sb['category']}'")
    templates = _templates()["templates"]
    tpl = templates.get(sb["template"])
    if tpl is None:
        rep.error(f"unknown template '{sb['template']}'")
    elif sb["category"] not in tpl["categories"]:
        rep.error(f"category '{sb['category']}' not supported by template '{sb['template']}' ({tpl['categories']})")
    if not isinstance(sb["episode"], int) or sb["episode"] < 1:
        rep.error("episode must be a positive integer")
    if not str(sb["learning_objective"]).strip():
        rep.error("learning_objective is empty")

    # assets
    for a in sb["assets"]:
        aid = a.get("id", "")
        if not ASSET_ID.match(str(aid)):
            rep.error(f"asset id '{aid}' invalid (lowercase letters, digits, underscore)")
        if aid in ctx["assets"]:
            rep.error(f"duplicate asset id '{aid}'")
        if a.get("kind") not in ALLOWED_KINDS:
            rep.error(f"asset '{aid}': kind must be one of {sorted(ALLOWED_KINDS)}")
        if not str(a.get("prompt", "")).strip():
            rep.error(f"asset '{aid}': image prompt missing")
        if re.search(r"\b(text|letters?|words?|caption|logo)\b", a.get("prompt", ""), re.I) and "no text" not in a.get("prompt", "").lower():
            rep.warn(f"asset '{aid}': prompt mentions text; images must contain no embedded text")
        for v in a.get("variants", []):
            if v not in MOODS:
                rep.error(f"asset '{aid}': unknown variant '{v}'")
        known = _procedural_names()
        proc = a.get("procedural", aid)
        if known and proc not in known:
            rep.error(f"asset '{aid}': no offline illustration '{proc}' "
                      f"(available: {', '.join(sorted(k for k in known if not k.startswith('bg_')))})")
        elif known:
            mismatch = _subject_mismatch(a, proc)
            if mismatch:
                rep.error(mismatch)
        ctx["assets"][aid] = a
    for c in sb["characters"]:
        for f in ("id", "name", "description", "asset"):
            if f not in c:
                rep.error(f"character missing '{f}': {c}")
        if c.get("asset") not in ctx["assets"]:
            rep.error(f"character '{c.get('id')}' uses undeclared asset '{c.get('asset')}'")

    # scenes
    scenes = sb["scenes"]
    ids = [s.get("id") for s in scenes]
    if len(ids) != len(set(ids)):
        rep.error("duplicate scene ids")
    for i, s in enumerate(scenes):
        validate_scene_fields(s, i, ctx, rep)
    validate_stage(scenes, rep)
    if tpl:
        validate_sequence(scenes, tpl, rep)
        if not tpl["min_scenes"] <= len(scenes) <= tpl["max_scenes"]:
            rep.error(f"{len(scenes)} scenes; template allows {tpl['min_scenes']}-{tpl['max_scenes']}")
    if scenes and scenes[0].get("type") not in ("kids_hook", "story_intro"):
        rep.error("first scene must be kids_hook or story_intro")
    if scenes and scenes[-1].get("type") != "kids_outro":
        rep.error("last scene must be kids_outro")

    # script check: only Malayalam (+ Latin in English lessons) may appear in narration and on screen
    english_ok = sb["category"] in ("english_alphabet", "english_vocabulary")
    for label, text in [(f"scene '{s.get('id')}' narration", str(s.get("narration", ""))) for s in scenes] + \
            ctx["screen_text"] + [("facebook.caption", str(sb["facebook"].get("caption", "")))]:
        bad = _foreign_script(text, allow_latin=english_ok or label == "facebook.caption")
        if bad:
            rep.error(f"{label}: contains {bad}; write it in Malayalam script only")

    # house style: words the teacher wants written a particular way
    for label, text in [(f"scene '{s.get('id')}' narration", str(s.get("narration", ""))) for s in scenes] + \
            ctx["screen_text"] + [("facebook.caption", str(sb["facebook"].get("caption", "")))]:
        for rx, wanted in STYLE_RULES:
            if rx.search(text):
                rep.error(f"{label}: {wanted}")

    # language and safety
    narration_all = " ".join(str(s.get("narration", "")) for s in scenes)
    letters = [ch for ch in narration_all if ch.isalpha()]
    ml = sum(1 for ch in letters if MALAYALAM.match(ch))
    if letters and ml / len(letters) < 0.6:
        rep.warn(f"only {ml / len(letters):.0%} of narration letters are Malayalam")
    blob = (narration_all + " " + " ".join(t for _, t in ctx["screen_text"]) + " " + str(sb["facebook"])).lower()
    for w in BLOCKED:
        if re.search(r"\b" + re.escape(w.lower()) + r"\b", blob) if w.isascii() else w in blob:
            rep.error(f"blocked/unsuitable word found: '{w}'")
    est = ctx["words"] / 1.9 + len(scenes) * 0.9
    rep.warn(f"estimated duration ~{est:.0f}s (real duration is measured after TTS)")
    if est < 15 or est > 75:
        rep.warn("estimated duration is far outside the 30-60s target")

    # facebook
    fb = sb["facebook"]
    if not str(fb.get("caption", "")).strip():
        rep.error("facebook.caption is empty")
    tags = fb.get("hashtags")
    if not isinstance(tags, list) or not 4 <= len(tags) <= 10 or not all(isinstance(t, str) and re.fullmatch(r"#\S+", t) for t in tags):
        rep.error("facebook.hashtags must be 4-10 strings starting with '#'")

    # queue consistency
    if check_queue:
        if not Path(queue_file).is_file():
            rep.error("publishing queue not found")
        else:
            q = [i for i in load_json(queue_file)["queue"] if i["id"] == sb["queue_id"]]
            if len(q) != 1:
                rep.error(f"queue_id '{sb['queue_id']}' must match exactly one queue entry")
            else:
                for k_sb, k_q in (("topic", "topic"), ("template", "template"), ("category", "category")):
                    if sb[k_sb] != q[0].get(k_q):
                        rep.error(f"{k_sb} '{sb[k_sb]}' differs from queue '{q[0].get(k_q)}'")
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("storyboard")
    ap.add_argument("--no-queue", action="store_true", help="skip queue consistency check")
    args = ap.parse_args(argv)
    sb = load_json(Path(args.storyboard))
    rep = validate_storyboard(sb, check_queue=not args.no_queue)
    for w in rep.warnings:
        print("WARNING:", w)
    for e in rep.errors:
        print("ERROR:", e)
    if rep.errors:
        print(f"INVALID: {len(rep.errors)} error(s)")
        return 1
    print(f"VALID: {sb['queue_id']} | {sb['title']} | {len(sb['scenes'])} scenes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
