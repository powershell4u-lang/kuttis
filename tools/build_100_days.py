"""Build the 100-day plan: queue entries + ready-made storyboards + a review sheet.

    python tools/build_100_days.py            # writes storyboards/KIDxxx.json, updates the queue,
                                              # writes docs/100_DAYS.md (narration of every day)

Days KID001-KID003, KID005, KID008, KID009 already exist and are kept as they are.
Every storyboard written here must pass the validator, otherwise the script stops.
House style: warm words, 'കേട്ടോ', 'ശബാഷ്', no 'അമ്മൂമ്മ' / 'വരൂ', numbers spoken one by one.
"""
from __future__ import annotations

import hashlib
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kids.config import QUEUE_FILE, load_json, write_json  # noqa: E402
from kids.validate import SHARED_ASSETS, validate_storyboard  # noqa: E402

N = ["", "ഒന്ന്", "രണ്ട്", "മൂന്ന്", "നാല്", "അഞ്ച്", "ആറ്", "ഏഴ്", "എട്ട്", "ഒമ്പത്", "പത്ത്"]
TAGS = {
    "malayalam_alphabet": "#അക്ഷരമാല", "numbers_counting": "#എണ്ണാം", "colors_shapes": "#നിറങ്ങൾ",
    "animals_birds": "#മൃഗങ്ങൾ", "fruits_vegetables": "#പഴങ്ങൾ", "good_habits": "#നല്ലശീലങ്ങൾ",
    "moral_story": "#കുട്ടിക്കഥകൾ", "malayalam_story": "#കുട്ടിക്കഥകൾ", "quiz": "#ഊഹിക്കാമോ",
    "general_knowledge": "#അറിവുകൾ", "rhyme": "#കുട്ടിപ്പാട്ടുകൾ", "english_alphabet": "#ABC",
    "english_vocabulary": "#EnglishForKids",
}
SERIES = {
    "malayalam_alphabet": "അക്ഷരമാല", "numbers_counting": "എണ്ണാം", "colors_shapes": "നിറങ്ങളും ആകൃതികളും",
    "animals_birds": "മൃഗങ്ങളും പക്ഷികളും", "fruits_vegetables": "പഴങ്ങളും പച്ചക്കറികളും",
    "good_habits": "നല്ല ശീലങ്ങൾ", "moral_story": "നല്ല കഥകൾ", "malayalam_story": "കുഞ്ഞിക്കഥകൾ",
    "quiz": "ഊഹിക്കാമോ?", "general_knowledge": "അറിവുകൾ", "rhyme": "പാട്ടുകൾ",
    "english_alphabet": "ABC", "english_vocabulary": "English Words",
}
TEMPLATE = {
    "malayalam_alphabet": "malayalam_alphabet", "numbers_counting": "counting_lesson",
    "colors_shapes": "colors_shapes", "animals_birds": "animal_intro", "fruits_vegetables": "animal_intro",
    "good_habits": "good_habit", "moral_story": "moral_story", "malayalam_story": "moral_story",
    "quiz": "guess_quiz", "general_knowledge": "guess_quiz", "rhyme": "nursery_rhyme",
    "english_alphabet": "english_vocabulary", "english_vocabulary": "english_vocabulary",
}
OUTRO = ["ഉമ്മ! നാളെ വീണ്ടും കാണാം കേട്ടോ!",
         "ഇഷ്ടമായോ? നാളെയും പുതിയ കാര്യം പഠിക്കാം കേട്ടോ. ഉമ്മ!",
         "കുഞ്ഞുങ്ങൾക്കായി പേജ് ഫോളോ ചെയ്യൂ. നാളെ കാണാം കേട്ടോ!"]


def asset(aid, kind="object", variants=None):
    a = {"id": aid, "kind": kind, "procedural": aid,
         "prompt": f"cute storybook illustration of a {aid.replace('_', ' ')}, soft pastel colors, white background, no text"}
    if variants:
        a["variants"] = variants
    return a


def outro(i):
    return {"id": "outro", "type": "kids_outro", "narration": OUTRO[i % len(OUTRO)]}


def fb(caption, category, extra=()):
    tags = ["#കുഞ്ഞുങ്ങൾക്കായി", "#MalayalamForKids", "#മലയാളം", TAGS[category], *extra]
    return {"caption": caption, "hashtags": list(dict.fromkeys(tags))[:8]}


def base(qid, category, title, objective, scenes, assets, caption, characters=None, extra_tags=()):
    # built-in shared pictures (sun, cloud, star, heart, ...) are always available: never redeclare them
    seen, clean = set(), []
    for a in assets:
        if a["id"] not in SHARED_ASSETS and a["id"] not in seen:
            seen.add(a["id"])
            clean.append(a)
    return {"schema_version": "1.0", "queue_id": qid, "category": category, "template": TEMPLATE[category],
            "episode": 0, "topic": title, "title": title, "learning_objective": objective,
            "characters": characters or [], "assets": clean, "scenes": scenes,
            "facebook": fb(caption, category, extra_tags)}


# ---- builders per template -------------------------------------------------
def alphabet(qid, letter, word, obj, line1, line2, caption):
    title = f"{letter} — {word}"
    scenes = [
        {"id": "hook", "type": "kids_hook", "title": title, "subtitle": "അക്ഷരം പഠിക്കാം", "hero": obj,
         "narration": "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു പുതിയ അക്ഷരം പഠിക്കാം!"},
        {"id": "letter", "type": "letter_reveal", "letter": letter, "asset": obj,
         "narration": f"ഇതാണ് {letter}. {letter} എന്ന അക്ഷരം. എല്ലാവരും ഒന്നിച്ചു പറഞ്ഞേ, {letter}!"},
        {"id": "word", "type": "word_reveal", "word": word, "asset": obj, "highlight": letter,
         "narration": f"{letter} കൊണ്ട് തുടങ്ങുന്ന വാക്ക് നോക്കൂ. {word}. {letter}, {word}."},
        {"id": "object", "type": "object_reveal", "asset": obj, "label": word, "narration": line1},
        {"id": "cheer", "type": "celebration", "text": title, "narration": line2},
        outro(len(qid)),
    ]
    return base(qid, "malayalam_alphabet", title, f"Recognise the letter '{letter}' through the word '{word}'.",
                scenes, [asset(obj)], caption)


def counting(qid, n, obj, plural, singular, intro_line, caption):
    nums = N[1:n + 1]
    title = f"{N[n]} {plural} എണ്ണാം"
    scenes = [
        {"id": "hook", "type": "kids_hook", "title": f"{N[n]} {plural}", "subtitle": "എണ്ണാം", "hero": obj,
         "narration": f"ചക്കരക്കുട്ടികളേ, നമുക്ക് ഇന്ന് {plural} എണ്ണിനോക്കാം!"},
        {"id": "intro", "type": "object_reveal", "asset": obj, "label": singular, "narration": intro_line},
        {"id": "count1", "type": "object_counting", "asset": obj, "count": n, "sync": nums,
         "narration": "നമുക്ക് പതുക്കെ എണ്ണാം. " + ", ".join(nums) + "."},
        {"id": "count2", "type": "object_counting", "asset": obj, "count": n, "sync": nums,
         "narration": "ഇനി എല്ലാവരും കൂടെ ഉറക്കെ പറഞ്ഞേ! " + ", ".join(nums) + "!"},
        {"id": "total", "type": "number_reveal", "number": n, "word": N[n], "asset": obj,
         "narration": f"ആകെ {N[n]} {plural}! {N[n]}!"},
        {"id": "cheer", "type": "celebration", "text": "ശബാഷ്!", "narration": "ആഹാ, എത്ര നന്നായി എണ്ണി! മിടുക്കർ!"},
        outro(n),
    ]
    return base(qid, "numbers_counting", title, f"Count from one to {n}.", scenes, [asset(obj)], caption)


def colour(qid, name, hexcol, objs, lines, caption):
    """objs: [(asset, label, narration)]; first object shown in the colour splash."""
    scenes = [
        {"id": "hook", "type": "kids_hook", "title": f"{name} നിറം", "subtitle": "നിറങ്ങൾ പഠിക്കാം", "hero": objs[0][0],
         "narration": lines[0]},
        {"id": "colour", "type": "color_reveal", "color": hexcol, "name": name, "asset": objs[0][0], "narration": lines[1]},
    ]
    for i, (a, label, narr) in enumerate(objs):
        scenes.append({"id": f"obj{i + 1}", "type": "object_reveal", "asset": a, "label": label, "narration": narr})
    scenes += [{"id": "cheer", "type": "celebration", "text": f"{name}!", "narration": lines[2]}, outro(len(name))]
    return base(qid, "colors_shapes", f"{name} നിറം", f"Recognise the colour {name}.", scenes,
                [asset(a) for a, _, _ in objs], caption)


def shape(qid, shape_id, name, hexcol, obj, obj_label, lines, caption):
    scenes = [
        {"id": "hook", "type": "kids_hook", "title": name, "subtitle": "ആകൃതികൾ പഠിക്കാം", "hero": obj, "narration": lines[0]},
        {"id": "shape", "type": "shape_reveal", "shape": shape_id, "name": name, "color": hexcol, "narration": lines[1]},
        {"id": "obj", "type": "object_reveal", "asset": obj, "label": obj_label, "narration": lines[2]},
        {"id": "cheer", "type": "celebration", "text": f"{name}!", "narration": lines[3]},
        outro(len(name)),
    ]
    return base(qid, "colors_shapes", name, f"Recognise the shape {shape_id}.", scenes, [asset(obj)], caption)


def intro(qid, category, obj, name, fact_label, lines, caption, kind="object"):
    """Animal / fruit introduction: hook, name, fact, a question with the answer, celebration."""
    scenes = [
        {"id": "hook", "type": "kids_hook", "title": name, "subtitle": "നമുക്ക് പരിചയപ്പെടാം", "hero": obj, "narration": lines[0]},
        {"id": "name", "type": "object_reveal", "asset": obj, "label": name, "narration": lines[1]},
        {"id": "fact", "type": "object_reveal", "asset": obj, "label": fact_label, "narration": lines[2]},
        {"id": "answer", "type": "answer_reveal", "asset": obj, "text": name, "narration": lines[3]},
        {"id": "cheer", "type": "celebration", "text": "മിടുക്കർ!", "narration": lines[4]},
        outro(len(name) + 1),
    ]
    return base(qid, category, name, f"Get to know: {obj.replace('_', ' ')}.", scenes, [asset(obj, kind)], caption)


def english(qid, category, letter, word, obj, ml_word, lines, caption):
    scenes = [
        {"id": "hook", "type": "kids_hook", "title": f"{letter} for {word}", "subtitle": "English പഠിക്കാം", "hero": obj,
         "narration": lines[0]},
        {"id": "letter", "type": "letter_reveal", "letter": letter, "asset": obj, "color": "#5B8DEF", "narration": lines[1]},
        {"id": "word", "type": "word_reveal", "word": word, "asset": obj, "highlight": letter, "narration": lines[2]},
        {"id": "meaning", "type": "object_reveal", "asset": obj, "label": ml_word, "narration": lines[3]},
        {"id": "cheer", "type": "celebration", "text": f"{letter} for {word}!", "narration": lines[4]},
        outro(len(word)),
    ]
    return base(qid, category, f"{letter} for {word} — {ml_word}", f"English letter {letter} and the word {word}.",
                scenes, [asset(obj)], caption)


COUNTDOWN = {"id": "wait", "type": "countdown", "from": 3, "sync": ["മൂന്ന്", "രണ്ട്", "ഒന്ന്"],
             "narration": "ആലോചിച്ചു നോക്കൂ. മൂന്ന്. രണ്ട്. ഒന്ന്."}


def guess(qid, obj, clue, answer, lines, caption):
    scenes = [
        {"id": "hook", "type": "kids_hook", "title": "ഊഹിക്കാമോ?", "subtitle": "ഒരു കുഞ്ഞു ചോദ്യം", "narration": lines[0]},
        {"id": "clue", "type": "guess_object", "clue": clue, "asset": obj, "narration": lines[1]},
        dict(COUNTDOWN),
        {"id": "answer", "type": "answer_reveal", "asset": obj, "text": answer, "narration": lines[2]},
        {"id": "cheer", "type": "celebration", "text": "ശബാഷ്!", "narration": lines[3]},
        outro(len(answer)),
    ]
    return base(qid, "quiz", f"ഊഹിക്കാമോ? {answer}", f"Guess the {obj.replace('_', ' ')} from a clue.", scenes,
                [asset(obj)], caption)


def gk(qid, question, options, answer_obj, answer_text, lines, caption, title):
    scenes = [
        {"id": "hook", "type": "kids_hook", "title": title, "subtitle": "ഒരു കുഞ്ഞു ചോദ്യം", "hero": answer_obj,
         "narration": lines[0]},
        {"id": "question", "type": "multiple_choice", "question": question,
         "options": [{"text": o} for o in options], "narration": lines[1]},
        dict(COUNTDOWN),
        {"id": "answer", "type": "answer_reveal", "asset": answer_obj, "text": answer_text, "narration": lines[2]},
        {"id": "cheer", "type": "celebration", "text": "ശബാഷ്!", "narration": lines[3]},
        outro(len(title)),
    ]
    return base(qid, "general_knowledge", title, f"General knowledge: {answer_text}.", scenes, [asset(answer_obj)], caption)


def habit(qid, title, kid, kid_name, obj, obj_label, lines, dialogue, moral, moral_line, caption, extra_char=None):
    kid_variants = ["happy", "sad"]
    chars = [{"id": kid, "name": kid_name, "description": f"cheerful {kid} with black hair", "asset": kid}]
    assets = [asset(kid, "character", kid_variants), asset(obj)]
    cast = [kid]
    if extra_char:
        chars.append({"id": extra_char[0], "name": extra_char[1], "description": extra_char[0], "asset": extra_char[0]})
        assets.append(asset(extra_char[0], "character"))
        cast.append(extra_char[0])
    scenes = [
        {"id": "intro", "type": "story_intro", "title": title, "background": "pastel", "characters": cast,
         "narration": lines[0]},
        {"id": "talk", "type": "character_dialogue", "asset": kid, "text": dialogue, "narration": lines[1]},
        {"id": "object", "type": "object_reveal", "asset": obj, "label": obj_label, "narration": lines[2]},
        {"id": "again", "type": "story_scene", "characters": [kid], "camera": "push", "narration": lines[3]},
        {"id": "happy", "type": "emotion_reveal", "asset": kid, "emotion": "happy", "narration": lines[4]},
        {"id": "moral", "type": "moral_message", "text": moral, "narration": moral_line},
        outro(len(title)),
    ]
    return base(qid, "good_habits", title, f"Good habit: {title}.", scenes, assets, caption, chars)


def rhyme(qid, title, objs, verses, caption):
    """objs: list of (asset, label) per verse."""
    scenes = [{"id": "hook", "type": "kids_hook", "title": title, "subtitle": "ഒരു കുഞ്ഞിപ്പാട്ട്", "hero": objs[0][0],
               "narration": "ചക്കരക്കുട്ടികളേ, നമുക്ക് ഒരു കുഞ്ഞിപ്പാട്ട് പാടാം!"}]
    for i, ((a, label), verse) in enumerate(zip(objs, verses)):
        scenes.append({"id": f"verse{i + 1}", "type": "object_reveal", "asset": a, "label": label, "narration": verse})
    scenes += [{"id": "cheer", "type": "celebration", "text": "എത്ര നന്നായി!", "narration": "ആഹാ, എത്ര നന്നായി പാടി! മിടുക്കർ!"},
               outro(len(title))]
    seen, assets = set(), []
    for a, _ in objs:
        if a not in seen:
            seen.add(a)
            assets.append(asset(a))
    return base(qid, "rhyme", title, "Sing an original Malayalam rhyme.", scenes, assets, caption)


def story(qid, category, title, cast, scenes, moral, moral_line, caption, objective, props=()):
    """cast: [(asset, name, variants)]"""
    chars = [{"id": a, "name": n, "description": f"cute {a}", "asset": a} for a, n, _ in cast]
    assets = [asset(a, "character", v or None) for a, _, v in cast] + [asset(p, "prop") for p in props]
    scenes = list(scenes) + [{"id": "moral", "type": "moral_message", "text": moral, "narration": moral_line},
                             outro(len(title))]
    return base(qid, category, title, objective, scenes, assets, caption, chars)


# ---- the 100-day content -------------------------------------------------------
def days():
    D = {}

    # --- re-made early days whose art now exists ---
    D["KID004"] = alphabet("KID004", "ആ", "ആന", "elephant",
                           "ആന വലിയൊരു മൃഗമാണ്. നീണ്ട തുമ്പിക്കൈയും വലിയ ചെവികളും ഉണ്ട്.",
                           "ആ, ആന! ഒന്നുകൂടി പറഞ്ഞേ. ആ, ആന! മിടുക്കർ!",
                           "ആ — ആന 🐘 ഇന്നത്തെ അക്ഷരം 'ആ'. കുട്ടികളോടൊപ്പം ഒന്നിച്ചു പറഞ്ഞു നോക്കൂ!")
    D["KID006"] = story(
        "KID006", "moral_story", "സത്യം പറഞ്ഞ അപ്പു",
        [("boy", "അപ്പു", ["sad", "happy"]), ("amma", "അമ്മ", ["happy"])],
        [
            {"id": "intro", "type": "story_intro", "title": "സത്യം പറഞ്ഞ അപ്പു", "background": "meadow",
             "characters": ["boy"], "props": [{"asset": "pot", "x": 2.6, "scale": 0.7}],
             "narration": "കുഞ്ഞുമക്കളേ, ഒരു കഥ കേൾക്കാം. അപ്പു മുറ്റത്ത് പന്തു കളിക്കുകയായിരുന്നു."},
            {"id": "oops", "type": "story_scene", "characters": ["boy"], "caption": "അയ്യോ! കുടം പൊട്ടി",
             "narration": "പന്ത് തട്ടി അമ്മയുടെ കുടം താഴെ വീണു പൊട്ടി."},
            {"id": "sad", "type": "emotion_reveal", "asset": "boy", "emotion": "sad",
             "narration": "അപ്പുവിന് പേടിയും സങ്കടവും ആയി."},
            {"id": "amma", "type": "character_enter", "asset": "amma", "position": "right",
             "narration": "അപ്പോൾ അമ്മ വന്നു."},
            {"id": "truth", "type": "character_dialogue", "asset": "boy", "text": "അമ്മേ, ഞാനാണ് പൊട്ടിച്ചത്",
             "narration": "അപ്പു പറഞ്ഞു: അമ്മേ, ഞാനാണ് അറിയാതെ കുടം പൊട്ടിച്ചത്."},
            {"id": "hug", "type": "character_dialogue", "asset": "amma", "text": "സത്യം പറഞ്ഞല്ലോ!",
             "narration": "അമ്മ ചിരിച്ചു. സത്യം പറഞ്ഞല്ലോ, എന്റെ മിടുക്കൻ!"},
            {"id": "happy", "type": "emotion_reveal", "asset": "boy", "emotion": "happy",
             "narration": "അപ്പുവിന് സന്തോഷമായി."},
        ],
        "എപ്പോഴും സത്യം പറയണം", "പൊന്നുമക്കളേ, തെറ്റു പറ്റിയാലും നമ്മൾ എപ്പോഴും സത്യം പറയണം, കേട്ടോ!",
        "സത്യം പറഞ്ഞ അപ്പു 💛 തെറ്റു പറ്റിയാലും സത്യം പറയുന്ന കുട്ടിയാണ് മിടുക്കൻ.",
        "Always tell the truth, even after a mistake.", props=["pot"])
    D["KID007"] = story(
        "KID007", "malayalam_story", "കാക്കയും കുടവും",
        [("crow", "കാക്ക", ["sad", "happy", "surprised"])],
        [
            {"id": "intro", "type": "story_intro", "title": "കാക്കയും കുടവും", "background": "meadow",
             "characters": ["crow"], "positions": ["left"],
             "narration": "കുഞ്ഞുമക്കളേ, ഒരു കഥ കേൾക്കാം. ഒരു ചൂടുള്ള ദിവസം ഒരു കാക്കയ്ക്ക് വല്ലാതെ ദാഹിച്ചു."},
            {"id": "pot", "type": "environment_transition", "background": "meadow",
             "props": [{"asset": "pot", "x": 2.4, "scale": 0.8}],
             "narration": "അപ്പോൾ കാക്ക ഒരു കുടം കണ്ടു."},
            {"id": "sad", "type": "emotion_reveal", "asset": "crow", "emotion": "sad",
             "narration": "കുടത്തിൽ കുറച്ചു വെള്ളമേ ഉള്ളൂ. കാക്കയുടെ കൊക്ക് വെള്ളത്തിൽ എത്തിയില്ല."},
            {"id": "idea", "type": "emotion_reveal", "asset": "crow", "emotion": "surprised",
             "narration": "അപ്പോൾ കാക്കയ്ക്ക് ഒരു ബുദ്ധി തോന്നി."},
            {"id": "stones", "type": "environment_transition", "background": "meadow",
             "props": [{"asset": "pebble", "x": 0.4, "scale": 0.45}],
             "narration": "കാക്ക ചെറിയ കല്ലുകൾ ഓരോന്നായി കുടത്തിലിട്ടു."},
            {"id": "move", "type": "character_move", "asset": "crow", "to": "middle", "style": "hop",
             "narration": "വെള്ളം പതുക്കെ മുകളിലേക്ക് വന്നു."},
            {"id": "drink", "type": "emotion_reveal", "asset": "crow", "emotion": "happy",
             "narration": "ആഹാ! കാക്ക സന്തോഷത്തോടെ വെള്ളം കുടിച്ചു."},
        ],
        "ബുദ്ധിയോടെ ശ്രമിച്ചാൽ വഴി കണ്ടെത്താം", "പൊന്നുമക്കളേ, ബുദ്ധിയോടെ ശ്രമിച്ചാൽ ഏതു പ്രശ്നത്തിനും വഴി കണ്ടെത്താം, കേട്ടോ!",
        "കാക്കയും കുടവും 🐦 ബുദ്ധിയോടെ ശ്രമിച്ചാൽ വഴി കണ്ടെത്താം!", "Think cleverly to solve a problem.",
        props=["pot", "pebble"])

    # --- days 10-100 ---
    D["KID010"] = intro("KID010", "animals_birds", "elephant", "ആന", "നീണ്ട തുമ്പിക്കൈ", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു വലിയ കൂട്ടുകാരനെ പരിചയപ്പെടാം!",
        "ഇതാണ് ആന. ആന വളരെ വലിയ ഒരു മൃഗമാണ്.",
        "ആനയ്ക്ക് നീണ്ട തുമ്പിക്കൈ ഉണ്ട്. തുമ്പിക്കൈ കൊണ്ട് ആന വെള്ളം കുടിക്കും.",
        "വലിയ ചെവിയും നീണ്ട തുമ്പിക്കൈയും ഉള്ള ഈ മൃഗം ഏതാ? ആന!",
        "ആഹാ, മിടുക്കർ! ആനയെ ഇഷ്ടമായോ?"], "ആനയെ പരിചയപ്പെടാം 🐘 നീണ്ട തുമ്പിക്കൈയുള്ള വലിയ കൂട്ടുകാരൻ!", "character")
    D["KID011"] = colour("KID011", "ചുവപ്പ്", "#E5383B",
                         [("tomato", "തക്കാളി", "ഇതാ തക്കാളി. തക്കാളിയുടെ നിറം ചുവപ്പാണ്."),
                          ("apple", "ആപ്പിൾ", "ഈ ആപ്പിളും ചുവപ്പാണ്. ആഹാ!! എന്തൊരു ഭംഗിയാ, അല്ലേ കുട്ടികളേ?")],
                         ["ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു നിറം പഠിക്കാം!",
                          "ഇതാണ് ചുവപ്പ് നിറം. എല്ലാവരും പറഞ്ഞേ, ചുവപ്പ്!",
                          "ചുവപ്പ്! നിങ്ങളുടെ വീട്ടിൽ ചുവപ്പ് നിറമുള്ള എന്തൊക്കെയുണ്ട്?"],
                         "ചുവപ്പ് നിറം ❤️ തക്കാളിയും ആപ്പിളും ചുവപ്പാണ്! കുട്ടികളോടൊപ്പം ചുവപ്പ് നിറമുള്ള സാധനങ്ങൾ കണ്ടുപിടിക്കൂ.")
    D["KID012"] = habit("KID012", "രാവിലെ പല്ല് തേക്കാം", "boy", "കണ്ണൻ", "toothbrush", "ടൂത്ത് ബ്രഷ്", [
        "കുഞ്ഞുമക്കളേ, ഇതാണ് നമ്മുടെ കണ്ണൻ. കണ്ണൻ രാവിലെ എഴുന്നേറ്റു.",
        "കണ്ണൻ പറഞ്ഞു: ഞാൻ പല്ല് തേക്കാൻ പോകുന്നു!",
        "ഇതാ ടൂത്ത് ബ്രഷ്. കുറച്ചു പേസ്റ്റ് വെച്ച് പതുക്കെ പല്ല് തേക്കണം.",
        "മുകളിലും താഴെയും നന്നായി തേച്ചു. പിന്നെ വായ കഴുകി.",
        "ആഹാ! കണ്ണന്റെ പല്ലുകൾ നല്ല വെളുത്ത് തിളങ്ങുന്നു."],
        "ഞാൻ പല്ല് തേക്കട്ടെ!", "രാവിലെയും രാത്രിയും പല്ല് തേക്കാം",
        "പൊന്നുമക്കളേ, രാവിലെയും രാത്രിയും പല്ല് തേക്കണം, കേട്ടോ!",
        "രാവിലെ പല്ല് തേക്കാം 🪥 കുഞ്ഞുങ്ങൾക്ക് നല്ലൊരു ശീലം.")
    D["KID013"] = alphabet("KID013", "ഇ", "ഇല", "leaf",
                           "ഇത് ഒരു പച്ച ഇല. മരങ്ങളിൽ ധാരാളം ഇലകൾ ഉണ്ട്.",
                           "ഇ, ഇല! ഒന്നുകൂടി പറഞ്ഞേ. ഇ, ഇല! ശബാഷ്!",
                           "ഇ — ഇല 🍃 ഇന്നത്തെ അക്ഷരം 'ഇ'. കുട്ടികളോടൊപ്പം ഒന്നിച്ചു പറയൂ!")
    D["KID014"] = counting("KID014", 4, "balloon", "ബലൂണുകൾ", "ബലൂൺ",
                           "ഇതാ ഒരു ചുവന്ന ബലൂൺ! ആഹാ!! എന്തൊരു ഭംഗിയാ, അല്ലേ കുട്ടികളേ?",
                           "നാല് ബലൂണുകൾ എണ്ണാം 🎈 ഒന്ന്, രണ്ട്, മൂന്ന്, നാല്!")
    D["KID015"] = story(
        "KID015", "malayalam_story", "സിംഹവും എലിയും",
        [("lion", "സിംഹം", ["sleepy", "sad", "happy"]), ("mouse", "എലി", ["surprised", "happy"])],
        [
            {"id": "intro", "type": "story_intro", "title": "സിംഹവും എലിയും", "background": "forest",
             "characters": ["lion"], "positions": ["right"],
             "narration": "കുഞ്ഞുമക്കളേ, ഒരു കഥ കേൾക്കാം. ഒരു കാട്ടിൽ ഒരു സിംഹം ഉണ്ടായിരുന്നു."},
            {"id": "sleep", "type": "emotion_reveal", "asset": "lion", "emotion": "sleepy",
             "narration": "ഒരു ദിവസം സിംഹം മരത്തണലിൽ സുഖമായി ഉറങ്ങുകയായിരുന്നു."},
            {"id": "mouse", "type": "character_enter", "asset": "mouse", "position": "left",
             "narration": "അപ്പോൾ ഒരു കുഞ്ഞ് എലി ഓടി വന്നു."},
            {"id": "sorry", "type": "character_dialogue", "asset": "mouse", "text": "എന്നെ വിട്ടേക്കൂ, ഞാൻ സഹായിക്കാം",
             "narration": "സിംഹം ഉണർന്നു. എലി പറഞ്ഞു: എന്നെ വിട്ടേക്കൂ, ഒരു ദിവസം ഞാൻ സഹായിക്കാം."},
            {"id": "laugh", "type": "character_dialogue", "asset": "lion", "text": "ശരി, പൊയ്ക്കോ!",
             "narration": "സിംഹം ചിരിച്ചുകൊണ്ട് എലിയെ വിട്ടു."},
            {"id": "stuck", "type": "emotion_reveal", "asset": "lion", "emotion": "sad",
             "narration": "കുറച്ചു ദിവസം കഴിഞ്ഞ് സിംഹം ഒരു വലയിൽ കുടുങ്ങി."},
            {"id": "help", "type": "character_move", "asset": "mouse", "to": "middle", "style": "run",
             "narration": "എലി ഓടി വന്നു. കുഞ്ഞു പല്ലുകൾ കൊണ്ട് വല മുറിച്ചു."},
            {"id": "free", "type": "emotion_reveal", "asset": "lion", "emotion": "happy",
             "narration": "സിംഹം രക്ഷപ്പെട്ടു! സിംഹം എലിയോട് നന്ദി പറഞ്ഞു."},
        ],
        "ചെറിയവർക്കും വലിയ സഹായം ചെയ്യാം", "പൊന്നുമക്കളേ, ആരെയും ചെറുതായി കാണരുത്. ചെറിയവർക്കും വലിയ സഹായം ചെയ്യാം, കേട്ടോ!",
        "സിംഹവും എലിയും 🦁🐭 ചെറിയവർക്കും വലിയ സഹായം ചെയ്യാൻ കഴിയും!",
        "Even small friends can give big help.")
    D["KID016"] = english("KID016", "english_alphabet", "B", "Ball", "ball", "പന്ത്", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു English അക്ഷരം പഠിക്കാം!",
        "ഇതാണ് B. എല്ലാവരും പറഞ്ഞേ, B!",
        "B for Ball. Ball.",
        "Ball എന്നാൽ പന്ത്. നമുക്ക് പന്ത് കളിക്കാൻ ഇഷ്ടമാണ്, അല്ലേ?",
        "B for Ball! ഒന്നുകൂടി പറഞ്ഞേ. B for Ball! ശബാഷ്!"], "B for Ball ⚽ Ball എന്നാൽ പന്ത്. കുട്ടികളോടൊപ്പം പറഞ്ഞു നോക്കൂ!")
    D["KID017"] = intro("KID017", "fruits_vegetables", "orange", "ഓറഞ്ച്", "മധുരവും പുളിയും", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു രുചിയുള്ള പഴം പരിചയപ്പെടാം!",
        "ഇതാണ് ഓറഞ്ച്. ഓറഞ്ചിന്റെ നിറവും ഓറഞ്ച് തന്നെ!",
        "ഓറഞ്ചിന്റെ തൊലി കളഞ്ഞാൽ ഉള്ളിൽ ചെറിയ അല്ലികൾ ഉണ്ട്. നല്ല മധുരവും കുറച്ചു പുളിയും.",
        "ഉരുണ്ട ഈ പഴം ഏതാ? ഓറഞ്ച്!",
        "ആഹാ, മിടുക്കർ! ഓറഞ്ച് കഴിക്കാൻ ഇഷ്ടമാണോ?"], "ഓറഞ്ച് 🍊 ഉരുണ്ട, മധുരമുള്ള പഴം. കുട്ടികളോടൊപ്പം പരിചയപ്പെടാം!")
    D["KID018"] = guess("KID018", "cat", "മ്യാവൂ എന്ന് കരയും", "പൂച്ച", [
        "ചക്കരക്കുട്ടികളേ, ഒരു കുഞ്ഞു ചോദ്യം! ഉത്തരം പറയാമോ?",
        "ഞാൻ മ്യാവൂ, മ്യാവൂ എന്ന് കരയും. എനിക്ക് പാൽ ഇഷ്ടമാണ്. ഞാൻ ആരാ?",
        "ഉത്തരം പൂച്ച! മ്യാവൂ!",
        "ശബാഷ്! നിങ്ങൾ ശരിയായി പറഞ്ഞോ?"], "ഊഹിക്കാമോ? 🐱 മ്യാവൂ എന്ന് കരയുന്നത് ആരാണ്?")
    D["KID019"] = rhyme("KID019", "പൂമ്പാറ്റ", [("butterfly", "പൂമ്പാറ്റ"), ("flower", "പൂവ്"), ("butterfly", "പല നിറം")], [
        "പാറിപ്പാറി വരുന്നേ, പൂമ്പാറ്റ വരുന്നേ.",
        "പൂവിൽ വന്നിരിക്കുന്നേ, തേൻ കുടിച്ചു ചിരിക്കുന്നേ.",
        "പല നിറമുള്ള ചിറകുമായി, പാറിപ്പോകും പൂമ്പാറ്റ."], "പൂമ്പാറ്റപ്പാട്ട് 🦋 കുട്ടികളോടൊപ്പം പാടാം!")
    D["KID020"] = shape("KID020", "circle", "വൃത്തം", "#6EC6FF", "ball", "പന്ത്", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു ആകൃതി പഠിക്കാം!",
        "ഇതാണ് വൃത്തം. വൃത്തത്തിന് കോണുകൾ ഇല്ല. എല്ലാവരും പറഞ്ഞേ, വൃത്തം!",
        "നോക്കൂ, നമ്മുടെ പന്തും വൃത്തം പോലെ ഉരുണ്ടതാണ്.",
        "വൃത്തം! ചുറ്റും നോക്കൂ, വേറെ എന്തൊക്കെ ഉരുണ്ടതാണ്?"], "വൃത്തം ⚪ ഉരുണ്ട ആകൃതി. പന്തും വൃത്തം പോലെയാണ്!")
    D["KID021"] = intro("KID021", "animals_birds", "dog", "നായ", "വീടിന് കാവൽ", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമ്മുടെ ഒരു നല്ല കൂട്ടുകാരനെ പരിചയപ്പെടാം!",
        "ഇതാണ് നായ. നായ ബൗ ബൗ എന്ന് കുരയ്ക്കും.",
        "നായ നമ്മുടെ വീടിന് കാവൽ നിൽക്കും. നായയ്ക്ക് നമ്മളോട് വലിയ സ്നേഹമാണ്.",
        "ബൗ ബൗ എന്ന് കുരയ്ക്കുന്നത് ആരാ? നായ!",
        "ആഹാ, മിടുക്കർ! നായയെ ഇഷ്ടമായോ?"], "നായ 🐶 നമ്മുടെ സ്നേഹമുള്ള കൂട്ടുകാരൻ!", "character")
    D["KID022"] = gk("KID022", "ഒരാഴ്ചയിൽ എത്ര ദിവസം?", ["അഞ്ച്", "ഏഴ്", "പത്ത്"], "sun", "ഏഴ് ദിവസം", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു കുഞ്ഞു ചോദ്യം!",
        "ഒരാഴ്ചയിൽ എത്ര ദിവസം ഉണ്ട്? അഞ്ച്? ഏഴ്? പത്ത്?",
        "ശരിയുത്തരം ഏഴ്! ഒരാഴ്ചയിൽ ഏഴ് ദിവസം ഉണ്ട്.",
        "ശബാഷ്! ഞായർ മുതൽ ശനി വരെ ഏഴ് ദിവസം."], "ഒരാഴ്ചയിൽ എത്ര ദിവസം? 📅 ഉത്തരം: ഏഴ്!", "ഒരാഴ്ചയിൽ എത്ര ദിവസം?")
    D["KID023"] = alphabet("KID023", "ഉ", "ഉറുമ്പ്", "ant",
                           "ഇതാണ് ഉറുമ്പ്. കുഞ്ഞനാണെങ്കിലും ഉറുമ്പ് നല്ല അധ്വാനിയാണ്.",
                           "ഉ, ഉറുമ്പ്! ഒന്നുകൂടി പറഞ്ഞേ. ഉ, ഉറുമ്പ്! മിടുക്കർ!",
                           "ഉ — ഉറുമ്പ് 🐜 ഇന്നത്തെ അക്ഷരം 'ഉ'. കുട്ടികളോടൊപ്പം പറഞ്ഞു നോക്കൂ!")
    D["KID024"] = habit("KID024", "കൈ കഴുകാം", "girl", "മിന്നു", "soap", "സോപ്പ്", [
        "കുഞ്ഞുമക്കളേ, ഇതാണ് നമ്മുടെ മിന്നു. മിന്നു കളി കഴിഞ്ഞ് വന്നു.",
        "മിന്നു പറഞ്ഞു: ഭക്ഷണത്തിന് മുൻപ് ഞാൻ കൈ കഴുകട്ടെ!",
        "ഇതാ സോപ്പ്. സോപ്പ് തേച്ച് കൈ നന്നായി തിരുമ്മണം.",
        "വിരലുകൾക്കിടയിലും നഖങ്ങളിലും നന്നായി കഴുകി. പിന്നെ വെള്ളത്തിൽ കഴുകി.",
        "ആഹാ! മിന്നുവിന്റെ കൈകൾ നല്ല വൃത്തിയായി."],
        "ഞാൻ കൈ കഴുകട്ടെ!", "ഭക്ഷണത്തിന് മുൻപ് കൈ കഴുകാം",
        "പൊന്നുമക്കളേ, ഭക്ഷണത്തിന് മുൻപും കളി കഴിഞ്ഞും കൈ കഴുകണം, കേട്ടോ!",
        "കൈ കഴുകാം 🧼 ഭക്ഷണത്തിന് മുൻപ് സോപ്പിട്ട് കൈ കഴുകുന്ന നല്ല ശീലം.")
    D["KID025"] = counting("KID025", 6, "fish", "മീനുകൾ", "മീൻ",
                           "ഇതാ ഒരു കുഞ്ഞു മീൻ! മീൻ വെള്ളത്തിൽ നീന്തി നടക്കും.",
                           "ആറ് മീനുകൾ എണ്ണാം 🐟 കുട്ടികളോടൊപ്പം ആറ് വരെ എണ്ണൂ!")
    D["KID026"] = colour("KID026", "മഞ്ഞ", "#FFD23F",
                         [("banana", "വാഴപ്പഴം", "ഇതാ വാഴപ്പഴം. പഴുത്ത വാഴപ്പഴം മഞ്ഞ നിറമാണ്."),
                          ("sun", "സൂര്യൻ", "ആകാശത്തെ സൂര്യനും മഞ്ഞ നിറത്തിൽ തിളങ്ങുന്നു.")],
                         ["ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു നിറം പഠിക്കാം!",
                          "ഇതാണ് മഞ്ഞ നിറം. എല്ലാവരും പറഞ്ഞേ, മഞ്ഞ!",
                          "മഞ്ഞ! നിങ്ങളുടെ ചുറ്റും മഞ്ഞ നിറമുള്ള എന്തൊക്കെയുണ്ട്?"],
                         "മഞ്ഞ നിറം 💛 വാഴപ്പഴവും സൂര്യനും മഞ്ഞയാണ്!")
    D["KID027"] = story(
        "KID027", "moral_story", "പങ്കുവയ്ക്കുന്ന അപ്പു",
        [("boy", "അപ്പു", ["happy"]), ("girl", "ചിന്നു", ["sad", "happy"])],
        [
            {"id": "intro", "type": "story_intro", "title": "പങ്കുവയ്ക്കുന്ന അപ്പു", "background": "meadow",
             "characters": ["boy"], "positions": ["left"], "props": [{"asset": "mango", "x": 0.6, "scale": 0.5}],
             "narration": "കുഞ്ഞുമക്കളേ, ഒരു കഥ കേൾക്കാം. അപ്പുവിന് അമ്മ രണ്ടു മാമ്പഴം കൊടുത്തു."},
            {"id": "chinnu", "type": "character_enter", "asset": "girl", "position": "right",
             "narration": "അപ്പോൾ കൂട്ടുകാരി ചിന്നു വന്നു."},
            {"id": "sad", "type": "emotion_reveal", "asset": "girl", "emotion": "sad",
             "narration": "ചിന്നുവിന്റെ കയ്യിൽ ഒന്നും ഇല്ലായിരുന്നു. ചിന്നുവിന് ചെറിയ സങ്കടം."},
            {"id": "share", "type": "character_dialogue", "asset": "boy", "text": "ഇതാ, ഒരെണ്ണം നിനക്ക്!",
             "narration": "അപ്പു പറഞ്ഞു: ചിന്നൂ, ഇതാ ഒരു മാമ്പഴം നിനക്ക്!"},
            {"id": "happy", "type": "emotion_reveal", "asset": "girl", "emotion": "happy",
             "narration": "ചിന്നുവിന് വലിയ സന്തോഷമായി. ചിന്നു നന്ദി പറഞ്ഞു."},
            {"id": "both", "type": "story_scene", "characters": ["boy", "girl"], "caption": "ഒന്നിച്ച് കഴിക്കാം",
             "narration": "രണ്ടുപേരും ഒന്നിച്ചിരുന്ന് മാമ്പഴം കഴിച്ചു. എന്ത് മധുരം!"},
        ],
        "പങ്കുവയ്ക്കുമ്പോൾ സന്തോഷം കൂടും", "പൊന്നുമക്കളേ, പങ്കുവയ്ക്കുമ്പോൾ എല്ലാവർക്കും സന്തോഷം കൂടും, കേട്ടോ!",
        "പങ്കുവയ്ക്കുന്ന അപ്പു 🥭 പങ്കുവയ്ക്കുമ്പോൾ സന്തോഷം ഇരട്ടിയാകും!", "Sharing makes everyone happy.",
        props=["mango"])
    D["KID028"] = english("KID028", "english_alphabet", "C", "Cat", "cat", "പൂച്ച", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു English അക്ഷരം പഠിക്കാം!",
        "ഇതാണ് C. എല്ലാവരും പറഞ്ഞേ, C!",
        "C for Cat. Cat.",
        "Cat എന്നാൽ പൂച്ച. പൂച്ച മ്യാവൂ എന്ന് കരയും.",
        "C for Cat! ഒന്നുകൂടി പറഞ്ഞേ. C for Cat! ശബാഷ്!"], "C for Cat 🐱 Cat എന്നാൽ പൂച്ച!")
    D["KID029"] = intro("KID029", "fruits_vegetables", "grapes", "മുന്തിരി", "കുലകളായി", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു കുഞ്ഞു പഴം പരിചയപ്പെടാം!",
        "ഇതാണ് മുന്തിരി. മുന്തിരി കുലകളായി ഉണ്ടാകും.",
        "ഒരു കുലയിൽ ധാരാളം ചെറിയ ഉരുണ്ട മുന്തിരികൾ. നല്ല മധുരമാണ്.",
        "കുലകളായി ഉണ്ടാകുന്ന ഈ പഴം ഏതാ? മുന്തിരി!",
        "ആഹാ, മിടുക്കർ! മുന്തിരി ഇഷ്ടമാണോ?"], "മുന്തിരി 🍇 കുലകളായി ഉണ്ടാകുന്ന മധുരമുള്ള പഴം!")
    D["KID030"] = guess("KID030", "parrot", "പച്ച നിറം, ചുവന്ന കൊക്ക്", "തത്ത", [
        "ചക്കരക്കുട്ടികളേ, ഒരു കുഞ്ഞു ചോദ്യം! ഉത്തരം പറയാമോ?",
        "എനിക്ക് പച്ച നിറമാണ്. ചുവന്ന വളഞ്ഞ കൊക്കുണ്ട്. ഞാൻ ആരാ?",
        "ഉത്തരം തത്ത! തത്തമ്മ!",
        "ശബാഷ്! നിങ്ങൾ ശരിയായി പറഞ്ഞോ?"], "ഊഹിക്കാമോ? 🦜 പച്ച നിറവും ചുവന്ന കൊക്കും ഉള്ള പക്ഷി!")
    D["KID031"] = intro("KID031", "animals_birds", "cow", "പശു", "നമുക്ക് പാൽ തരും", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു നല്ല മൃഗത്തെ പരിചയപ്പെടാം!",
        "ഇതാണ് പശു. പശു അംബേ എന്ന് കരയും.",
        "പശു പുല്ല് തിന്നും. പശു നമുക്ക് പാൽ തരും.",
        "നമുക്ക് പാൽ തരുന്നത് ആരാ? പശു!",
        "ആഹാ, മിടുക്കർ! പാൽ കുടിക്കാൻ ഇഷ്ടമാണോ?"], "പശു 🐄 നമുക്ക് പാൽ തരുന്ന നല്ല മൃഗം!", "character")
    D["KID032"] = rhyme("KID032", "മഴപ്പാട്ട്", [("cloud", "മേഘം"), ("umbrella", "കുട"), ("flower", "പൂക്കൾ")], [
        "കറുത്ത മേഘം വന്നല്ലോ, മഴ ചാറി വന്നല്ലോ.",
        "കുടയും ചൂടി നടക്കാം, മഴയത്ത് പാട്ടു പാടാം.",
        "പൂക്കൾ ചിരിച്ചു നിൽക്കുന്നു, മഴയെ സ്നേഹിച്ചു നിൽക്കുന്നു."], "മഴപ്പാട്ട് ☔ കുട്ടികളോടൊപ്പം പാടാം!")
    D["KID033"] = shape("KID033", "star", "നക്ഷത്രം", "#FFD23F", "star_badge", "നക്ഷത്രം", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു ആകൃതി പഠിക്കാം!",
        "ഇതാണ് നക്ഷത്രം. നക്ഷത്രത്തിന് അഞ്ച് മുനകൾ ഉണ്ട്. എല്ലാവരും പറഞ്ഞേ, നക്ഷത്രം!",
        "രാത്രിയിൽ ആകാശത്ത് നക്ഷത്രങ്ങൾ തിളങ്ങും.",
        "നക്ഷത്രം! മിന്നി മിന്നി തിളങ്ങുന്ന നക്ഷത്രം!"], "നക്ഷത്രം ⭐ അഞ്ച് മുനകളുള്ള ആകൃതി!")
    D["KID034"] = alphabet("KID034", "ഊ", "ഊഞ്ഞാൽ", "swing",
                           "ഇതാണ് ഊഞ്ഞാൽ. ഊഞ്ഞാലാടാൻ എന്ത് രസമാണ്!",
                           "ഊ, ഊഞ്ഞാൽ! ഒന്നുകൂടി പറഞ്ഞേ. ഊ, ഊഞ്ഞാൽ! ശബാഷ്!",
                           "ഊ — ഊഞ്ഞാൽ 🌳 ഇന്നത്തെ അക്ഷരം 'ഊ'.")
    D["KID035"] = gk("KID035", "നമ്മുടെ ദേശീയ പക്ഷി ഏത്?", ["കാക്ക", "മയിൽ", "താറാവ്"], "peacock", "മയിൽ", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു കുഞ്ഞു ചോദ്യം!",
        "നമ്മുടെ രാജ്യത്തിന്റെ ദേശീയ പക്ഷി ഏതാണ്? കാക്ക? മയിൽ? താറാവ്?",
        "ശരിയുത്തരം മയിൽ! നമ്മുടെ ദേശീയ പക്ഷി മയിലാണ്.",
        "ശബാഷ്! മയിലിന് ഭംഗിയുള്ള നീണ്ട പീലികൾ ഉണ്ട്."], "നമ്മുടെ ദേശീയ പക്ഷി 🦚 മയിൽ!", "ദേശീയ പക്ഷി ഏത്?")
    D["KID036"] = habit("KID036", "നന്ദി പറയാം", "boy", "കണ്ണൻ", "book", "പുസ്തകം", [
        "കുഞ്ഞുമക്കളേ, ഇതാ കണ്ണനും അമ്മയും.",
        "അമ്മ കണ്ണന് ഒരു പുതിയ പുസ്തകം കൊടുത്തു. കണ്ണൻ പറഞ്ഞു: നന്ദി അമ്മേ!",
        "ഇതാ പുതിയ കഥാപുസ്തകം. ആരെങ്കിലും എന്തെങ്കിലും തന്നാൽ നമ്മൾ നന്ദി പറയണം.",
        "കണ്ണൻ സന്തോഷത്തോടെ പുസ്തകം വായിച്ചു.",
        "നന്ദി പറയുമ്പോൾ എല്ലാവർക്കും സന്തോഷമാകും."],
        "നന്ദി അമ്മേ!", "എന്തെങ്കിലും കിട്ടിയാൽ നന്ദി പറയാം",
        "പൊന്നുമക്കളേ, ആരെങ്കിലും സഹായിച്ചാൽ നന്ദി പറയണം, കേട്ടോ!",
        "നന്ദി പറയാം 🙏 കുഞ്ഞുങ്ങൾക്ക് നല്ലൊരു ശീലം.", extra_char=("amma", "അമ്മ"))
    D["KID037"] = counting("KID037", 7, "star_badge", "നക്ഷത്രങ്ങൾ", "നക്ഷത്രം",
                           "ഇതാ ഒരു ചിരിക്കുന്ന നക്ഷത്രം! മിന്നി മിന്നി തിളങ്ങുന്നു.",
                           "ഏഴ് നക്ഷത്രങ്ങൾ എണ്ണാം ⭐ കുട്ടികളോടൊപ്പം ഏഴ് വരെ എണ്ണൂ!")
    D["KID038"] = colour("KID038", "പച്ച", "#4DA65A",
                         [("leaf", "ഇല", "ഇതാ ഒരു ഇല. ഇലയുടെ നിറം പച്ചയാണ്."),
                          ("parrot", "തത്ത", "നമ്മുടെ തത്തയും പച്ച നിറമാണ്!")],
                         ["ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു നിറം പഠിക്കാം!",
                          "ഇതാണ് പച്ച നിറം. എല്ലാവരും പറഞ്ഞേ, പച്ച!",
                          "പച്ച! പുറത്തു നോക്കൂ, എത്ര പച്ച മരങ്ങൾ!"],
                         "പച്ച നിറം 💚 ഇലയും തത്തയും പച്ചയാണ്!")
    D["KID039"] = story(
        "KID039", "malayalam_story", "കുരങ്ങനും മാമ്പഴവും",
        [("monkey", "കുരങ്ങൻ", ["happy", "surprised"]), ("rabbit", "മുയൽ", ["sad", "happy"])],
        [
            {"id": "intro", "type": "story_intro", "title": "കുരങ്ങനും മാമ്പഴവും", "background": "forest",
             "characters": ["monkey"], "positions": ["left"], "props": [{"asset": "tree", "x": -3.2, "scale": 1.0}],
             "narration": "കുഞ്ഞുമക്കളേ, ഒരു കഥ കേൾക്കാം. ഒരു കാട്ടിൽ ഒരു കുസൃതിക്കുരങ്ങൻ ഉണ്ടായിരുന്നു."},
            {"id": "mango", "type": "environment_transition", "background": "forest",
             "props": [{"asset": "mango", "x": 0.3, "scale": 0.5}],
             "narration": "കുരങ്ങൻ മരത്തിൽ നിന്ന് ഒരു വലിയ മാമ്പഴം പറിച്ചു."},
            {"id": "rabbit", "type": "character_enter", "asset": "rabbit", "position": "right",
             "narration": "അപ്പോൾ ഒരു കുഞ്ഞു മുയൽ വന്നു."},
            {"id": "sad", "type": "emotion_reveal", "asset": "rabbit", "emotion": "sad",
             "narration": "മുയലിന് വിശക്കുന്നുണ്ടായിരുന്നു. മുയലിന് മരത്തിൽ കയറാൻ അറിയില്ല."},
            {"id": "think", "type": "emotion_reveal", "asset": "monkey", "emotion": "surprised",
             "narration": "കുരങ്ങൻ ആലോചിച്ചു."},
            {"id": "share", "type": "character_dialogue", "asset": "monkey", "text": "നമുക്ക് പങ്കിട്ട് കഴിക്കാം!",
             "narration": "കുരങ്ങൻ പറഞ്ഞു: വാ കൂട്ടുകാരാ, നമുക്ക് പങ്കിട്ട് കഴിക്കാം!"},
            {"id": "happy", "type": "emotion_reveal", "asset": "rabbit", "emotion": "happy",
             "narration": "മുയലിന് വലിയ സന്തോഷമായി. രണ്ടുപേരും നല്ല കൂട്ടുകാരായി."},
        ],
        "കൂട്ടുകാരുമായി പങ്കുവയ്ക്കാം", "പൊന്നുമക്കളേ, നമുക്കുള്ളത് കൂട്ടുകാരുമായി പങ്കുവയ്ക്കണം, കേട്ടോ!",
        "കുരങ്ങനും മാമ്പഴവും 🐒🥭 പങ്കുവയ്ക്കുന്നവർക്ക് ധാരാളം കൂട്ടുകാർ!", "Share with friends.",
        props=["mango", "tree"])
    D["KID040"] = english("KID040", "english_alphabet", "D", "Dog", "dog", "നായ", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു English അക്ഷരം പഠിക്കാം!",
        "ഇതാണ് D. എല്ലാവരും പറഞ്ഞേ, D!",
        "D for Dog. Dog.",
        "Dog എന്നാൽ നായ. നായ ബൗ ബൗ എന്ന് കുരയ്ക്കും.",
        "D for Dog! ഒന്നുകൂടി പറഞ്ഞേ. D for Dog! ശബാഷ്!"], "D for Dog 🐶 Dog എന്നാൽ നായ!")
    D["KID041"] = intro("KID041", "fruits_vegetables", "watermelon", "തണ്ണിമത്തൻ", "ഉള്ളിൽ ചുവപ്പ്", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു വലിയ പഴം പരിചയപ്പെടാം!",
        "ഇതാണ് തണ്ണിമത്തൻ. പുറത്ത് പച്ച, ഉള്ളിൽ ചുവപ്പ്.",
        "തണ്ണിമത്തനിൽ ധാരാളം വെള്ളം ഉണ്ട്. ചൂടുകാലത്ത് കഴിക്കാൻ നല്ലതാണ്.",
        "പുറത്ത് പച്ചയും ഉള്ളിൽ ചുവപ്പും ഉള്ള പഴം ഏതാ? തണ്ണിമത്തൻ!",
        "ആഹാ, മിടുക്കർ! തണ്ണിമത്തൻ ഇഷ്ടമാണോ?"], "തണ്ണിമത്തൻ 🍉 പുറത്ത് പച്ച, ഉള്ളിൽ ചുവപ്പ്!")
    D["KID042"] = intro("KID042", "animals_birds", "parrot", "തത്ത", "സംസാരിക്കുന്ന പക്ഷി", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു പച്ച പക്ഷിയെ പരിചയപ്പെടാം!",
        "ഇതാണ് തത്ത. തത്തയ്ക്ക് പച്ച നിറവും ചുവന്ന കൊക്കും ഉണ്ട്.",
        "തത്ത നമ്മൾ പറയുന്നത് കേട്ട് തിരിച്ചു പറയും!",
        "പച്ച നിറമുള്ള ഈ പക്ഷി ഏതാ? തത്ത!",
        "ആഹാ, മിടുക്കർ! തത്തമ്മേ, പൂച്ച പൂച്ച!"], "തത്ത 🦜 പച്ച നിറമുള്ള മിടുക്കി പക്ഷി!", "character")
    D["KID043"] = guess("KID043", "mango", "മഞ്ഞ നിറം, നല്ല മധുരം", "മാമ്പഴം", [
        "ചക്കരക്കുട്ടികളേ, ഒരു കുഞ്ഞു ചോദ്യം! ഉത്തരം പറയാമോ?",
        "ഞാൻ ഒരു പഴമാണ്. പഴുത്താൽ മഞ്ഞ നിറം. നല്ല മധുരം. ഞാൻ ആരാ?",
        "ഉത്തരം മാമ്പഴം! മധുരമുള്ള മാമ്പഴം!",
        "ശബാഷ്! നിങ്ങൾ ശരിയായി പറഞ്ഞോ?"], "ഊഹിക്കാമോ? 🥭 മഞ്ഞ നിറമുള്ള മധുരമുള്ള പഴം!")
    D["KID044"] = alphabet("KID044", "എ", "എലി", "mouse",
                           "ഇതാണ് എലി. എലിക്ക് വലിയ ചെവികളും നീണ്ട വാലും ഉണ്ട്.",
                           "എ, എലി! ഒന്നുകൂടി പറഞ്ഞേ. എ, എലി! മിടുക്കർ!",
                           "എ — എലി 🐭 ഇന്നത്തെ അക്ഷരം 'എ'.")
    D["KID045"] = rhyme("KID045", "ആനപ്പാട്ട്", [("elephant", "ആന"), ("elephant", "തുമ്പിക്കൈ"), ("water_glass", "വെള്ളം")], [
        "ആന വരുന്നേ, ആന വരുന്നേ, ആടി ആടി ആന വരുന്നേ.",
        "നീണ്ട തുമ്പിക്കൈ ആട്ടി, വലിയ ചെവികൾ വീശി.",
        "തുമ്പിക്കൈയിൽ വെള്ളം കോരി, ശൂ എന്ന് ചീറ്റി ആന."], "ആനപ്പാട്ട് 🐘 കുട്ടികളോടൊപ്പം പാടാം!")
    D["KID046"] = shape("KID046", "heart", "ഹൃദയം", "#FF6B8B", "heart", "സ്നേഹം", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു ആകൃതി പഠിക്കാം!",
        "ഇതാണ് ഹൃദയത്തിന്റെ ആകൃതി. എല്ലാവരും പറഞ്ഞേ, ഹൃദയം!",
        "ഈ ആകൃതി സ്നേഹത്തിന്റെ അടയാളമാണ്.",
        "ഹൃദയം! നമ്മൾ എല്ലാവരെയും സ്നേഹിക്കും!"], "ഹൃദയം ❤️ സ്നേഹത്തിന്റെ ആകൃതി!")
    D["KID047"] = habit("KID047", "വെള്ളം കുടിക്കാം", "girl", "മിന്നു", "water_glass", "വെള്ളം", [
        "കുഞ്ഞുമക്കളേ, ഇതാണ് നമ്മുടെ മിന്നു. മിന്നു ഓടിക്കളിച്ചു ക്ഷീണിച്ചു.",
        "മിന്നു പറഞ്ഞു: എനിക്ക് ദാഹിക്കുന്നു!",
        "ഇതാ ഒരു ഗ്ലാസ് വെള്ളം. ഇടയ്ക്കിടെ വെള്ളം കുടിക്കണം.",
        "മിന്നു പതുക്കെ വെള്ളം കുടിച്ചു.",
        "ആഹാ! മിന്നുവിന് വീണ്ടും ഉന്മേഷമായി."],
        "എനിക്ക് ദാഹിക്കുന്നു!", "ദിവസവും ധാരാളം വെള്ളം കുടിക്കാം",
        "പൊന്നുമക്കളേ, ദിവസവും ധാരാളം വെള്ളം കുടിക്കണം, കേട്ടോ!",
        "വെള്ളം കുടിക്കാം 💧 കുഞ്ഞുങ്ങൾക്ക് നല്ലൊരു ശീലം.")
    D["KID048"] = counting("KID048", 8, "apple", "ആപ്പിളുകൾ", "ആപ്പിൾ",
                           "ഇതാ ഒരു ചുവന്ന ആപ്പിൾ! നല്ല രുചിയുള്ള പഴം.",
                           "എട്ട് ആപ്പിളുകൾ എണ്ണാം 🍎 കുട്ടികളോടൊപ്പം എട്ട് വരെ എണ്ണൂ!")
    D["KID049"] = gk("KID049", "നമ്മുടെ ദേശീയ ഫലം ഏത്?", ["മാമ്പഴം", "ആപ്പിൾ", "ഓറഞ്ച്"], "mango", "മാമ്പഴം", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു കുഞ്ഞു ചോദ്യം!",
        "നമ്മുടെ രാജ്യത്തിന്റെ ദേശീയ ഫലം ഏതാണ്? മാമ്പഴം? ആപ്പിൾ? ഓറഞ്ച്?",
        "ശരിയുത്തരം മാമ്പഴം! നമ്മുടെ ദേശീയ ഫലം മാമ്പഴമാണ്.",
        "ശബാഷ്! മാമ്പഴം പഴങ്ങളുടെ രാജാവാണ്."], "നമ്മുടെ ദേശീയ ഫലം 🥭 മാമ്പഴം!", "ദേശീയ ഫലം ഏത്?")
    D["KID050"] = colour("KID050", "ഓറഞ്ച്", "#FF9F43",
                         [("orange", "ഓറഞ്ച്", "ഇതാ ഓറഞ്ച് പഴം. ഇതിന്റെ നിറവും ഓറഞ്ച് തന്നെ!"),
                          ("pumpkin", "മത്തങ്ങ", "മത്തങ്ങയും ഓറഞ്ച് നിറമാണ്.")],
                         ["ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു നിറം പഠിക്കാം!",
                          "ഇതാണ് ഓറഞ്ച് നിറം. എല്ലാവരും പറഞ്ഞേ, ഓറഞ്ച്!",
                          "ഓറഞ്ച്! ചുറ്റും നോക്കൂ, ഓറഞ്ച് നിറം എവിടെയൊക്കെ ഉണ്ട്?"],
                         "ഓറഞ്ച് നിറം 🧡 ഓറഞ്ചും മത്തങ്ങയും!")
    D["KID051"] = story(
        "KID051", "malayalam_story", "ചിന്നുവും പൂമ്പാറ്റയും",
        [("girl", "ചിന്നു", ["happy", "surprised"])],
        [
            {"id": "intro", "type": "story_intro", "title": "ചിന്നുവും പൂമ്പാറ്റയും", "background": "meadow",
             "characters": ["girl"], "positions": ["left"], "props": [{"asset": "flower", "x": 2.6, "scale": 0.7}],
             "narration": "കുഞ്ഞുമക്കളേ, ഒരു കഥ കേൾക്കാം. ചിന്നു പൂന്തോട്ടത്തിൽ കളിക്കുകയായിരുന്നു."},
            {"id": "see", "type": "emotion_reveal", "asset": "girl", "emotion": "surprised",
             "narration": "അപ്പോൾ ചിന്നു ഒരു ഭംഗിയുള്ള പൂമ്പാറ്റയെ കണ്ടു."},
            {"id": "fly", "type": "environment_transition", "background": "meadow",
             "props": [{"asset": "butterfly", "x": 1.2, "scale": 0.5}],
             "narration": "പൂമ്പാറ്റ പൂവിൽ നിന്ന് പൂവിലേക്ക് പാറി നടന്നു."},
            {"id": "want", "type": "character_dialogue", "asset": "girl", "text": "ഞാൻ പിടിക്കട്ടെ?",
             "narration": "ചിന്നു ആലോചിച്ചു: ഞാൻ പൂമ്പാറ്റയെ പിടിക്കട്ടെ?"},
            {"id": "no", "type": "character_dialogue", "asset": "girl", "text": "വേണ്ട, പാറി നടക്കട്ടെ!",
             "narration": "പിന്നെ ചിന്നു പറഞ്ഞു: വേണ്ട, പൂമ്പാറ്റ സന്തോഷമായി പാറി നടക്കട്ടെ!"},
            {"id": "happy", "type": "emotion_reveal", "asset": "girl", "emotion": "happy",
             "narration": "പൂമ്പാറ്റ ചിന്നുവിന്റെ ചുറ്റും പാറി. ചിന്നുവിന് സന്തോഷമായി."},
        ],
        "എല്ലാ ജീവികളെയും സ്നേഹിക്കാം", "പൊന്നുമക്കളേ, പൂമ്പാറ്റയെയും എല്ലാ കുഞ്ഞു ജീവികളെയും നമ്മൾ സ്നേഹിക്കണം, കേട്ടോ!",
        "ചിന്നുവും പൂമ്പാറ്റയും 🦋 എല്ലാ ജീവികളെയും സ്നേഹിക്കാം!", "Be kind to all living things.",
        props=["flower", "butterfly"])
    D["KID052"] = english("KID052", "english_alphabet", "E", "Elephant", "elephant", "ആന", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു English അക്ഷരം പഠിക്കാം!",
        "ഇതാണ് E. എല്ലാവരും പറഞ്ഞേ, E!",
        "E for Elephant. Elephant.",
        "Elephant എന്നാൽ ആന. ആനയ്ക്ക് നീണ്ട തുമ്പിക്കൈ ഉണ്ട്.",
        "E for Elephant! ഒന്നുകൂടി പറഞ്ഞേ. E for Elephant! ശബാഷ്!"], "E for Elephant 🐘 Elephant എന്നാൽ ആന!")
    D["KID053"] = intro("KID053", "animals_birds", "duck", "താറാവ്", "വെള്ളത്തിൽ നീന്തും", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു മഞ്ഞ കൂട്ടുകാരിയെ പരിചയപ്പെടാം!",
        "ഇതാണ് താറാവ്. താറാവ് ക്വാക്ക് ക്വാക്ക് എന്ന് കരയും.",
        "താറാവിന് വെള്ളത്തിൽ നീന്താൻ വലിയ ഇഷ്ടമാണ്.",
        "ക്വാക്ക് ക്വാക്ക് എന്ന് കരയുന്നത് ആരാ? താറാവ്!",
        "ആഹാ, മിടുക്കർ! താറാവിനെ ഇഷ്ടമായോ?"], "താറാവ് 🦆 വെള്ളത്തിൽ നീന്തുന്ന കൂട്ടുകാരി!", "character")
    D["KID054"] = intro("KID054", "fruits_vegetables", "tomato", "തക്കാളി", "കറിക്ക് രുചി", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു ചുവന്ന പച്ചക്കറി പരിചയപ്പെടാം!",
        "ഇതാണ് തക്കാളി. പഴുത്ത തക്കാളി ചുവപ്പാണ്.",
        "അമ്മ കറിയിൽ തക്കാളി ഇടും. കറിക്ക് നല്ല രുചി കിട്ടും.",
        "ചുവന്ന് ഉരുണ്ട ഇത് ഏതാ? തക്കാളി!",
        "ആഹാ, മിടുക്കർ! തക്കാളി ഇഷ്ടമാണോ?"], "തക്കാളി 🍅 ചുവന്ന് ഉരുണ്ട പച്ചക്കറി!")
    D["KID055"] = guess("KID055", "carrot", "ഓറഞ്ച് നിറം, മുയലിന് ഇഷ്ടം", "കാരറ്റ്", [
        "ചക്കരക്കുട്ടികളേ, ഒരു കുഞ്ഞു ചോദ്യം! ഉത്തരം പറയാമോ?",
        "എനിക്ക് ഓറഞ്ച് നിറം. മുകളിൽ പച്ച ഇലകൾ. മുയലിന് എന്നെ വലിയ ഇഷ്ടമാണ്. ഞാൻ ആരാ?",
        "ഉത്തരം കാരറ്റ്!",
        "ശബാഷ്! കാരറ്റ് കണ്ണിന് നല്ലതാണ്."], "ഊഹിക്കാമോ? 🥕 മുയലിന് ഇഷ്ടമുള്ള പച്ചക്കറി!")
    D["KID056"] = alphabet("KID056", "ഏ", "ഏണി", "ladder",
                           "ഇതാണ് ഏണി. ഏണിയിൽ കയറി ഉയരത്തിൽ എത്താം. മുതിർന്നവർ കൂടെ വേണം, കേട്ടോ.",
                           "ഏ, ഏണി! ഒന്നുകൂടി പറഞ്ഞേ. ഏ, ഏണി! മിടുക്കർ!",
                           "ഏ — ഏണി 🪜 ഇന്നത്തെ അക്ഷരം 'ഏ'.")
    D["KID057"] = rhyme("KID057", "അമ്പിളിമാമൻ", [("moon", "അമ്പിളി"), ("star_badge", "നക്ഷത്രം"), ("moon", "ചിരി")], [
        "അമ്പിളിമാമാ, അമ്പിളിമാമാ, ആകാശത്ത് ചിരിക്കും മാമാ.",
        "കൂട്ടിന് മിന്നും നക്ഷത്രങ്ങൾ, കൂടെ കളിക്കും മേഘങ്ങൾ.",
        "രാത്രി മുഴുവൻ വെളിച്ചം തന്ന്, ഞങ്ങളെ നോക്കി ചിരിക്കും മാമാ."], "അമ്പിളിമാമൻ 🌙 കുട്ടികളോടൊപ്പം പാടാം!")
    D["KID058"] = shape("KID058", "triangle", "ത്രികോണം", "#7BD389", "watermelon", "തണ്ണിമത്തൻ", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു ആകൃതി പഠിക്കാം!",
        "ഇതാണ് ത്രികോണം. ത്രികോണത്തിന് മൂന്ന് വശങ്ങൾ ഉണ്ട്. എല്ലാവരും പറഞ്ഞേ, ത്രികോണം!",
        "നോക്കൂ, ഈ തണ്ണിമത്തൻ കഷണവും ത്രികോണം പോലെയാണ്.",
        "ത്രികോണം! ഒന്ന്, രണ്ട്, മൂന്ന് വശങ്ങൾ!"], "ത്രികോണം 🔺 മൂന്ന് വശങ്ങളുള്ള ആകൃതി!")
    D["KID059"] = habit("KID059", "നേരത്തെ ഉറങ്ങാം", "boy", "കണ്ണൻ", "moon", "രാത്രി", [
        "കുഞ്ഞുമക്കളേ, ഇതാണ് കണ്ണൻ. രാത്രിയായി.",
        "കണ്ണൻ പറഞ്ഞു: എനിക്ക് ഉറക്കം വരുന്നു!",
        "ആകാശത്ത് അമ്പിളിമാമൻ വന്നു. ഉറങ്ങാൻ സമയമായി.",
        "കണ്ണൻ പല്ല് തേച്ച് നേരത്തെ ഉറങ്ങാൻ കിടന്നു.",
        "രാവിലെ കണ്ണൻ ഉന്മേഷത്തോടെ എഴുന്നേറ്റു."],
        "എനിക്ക് ഉറക്കം വരുന്നു!", "നേരത്തെ ഉറങ്ങാം, നേരത്തെ ഉണരാം",
        "പൊന്നുമക്കളേ, നേരത്തെ ഉറങ്ങിയാൽ നമുക്ക് നല്ല ഉന്മേഷം കിട്ടും, കേട്ടോ!",
        "നേരത്തെ ഉറങ്ങാം 🌙 കുഞ്ഞുങ്ങൾക്ക് നല്ലൊരു ശീലം.")
    D["KID060"] = counting("KID060", 9, "ball", "പന്തുകൾ", "പന്ത്",
                           "ഇതാ ഒരു നിറമുള്ള പന്ത്! പന്ത് കളിക്കാൻ എന്ത് രസമാണ്!",
                           "ഒമ്പത് പന്തുകൾ എണ്ണാം ⚽ കുട്ടികളോടൊപ്പം ഒമ്പത് വരെ എണ്ണൂ!")
    D["KID061"] = gk("KID061", "സൂര്യൻ ഉദിക്കുന്നത് എവിടെ?", ["കിഴക്ക്", "പടിഞ്ഞാറ്"], "sun", "കിഴക്ക്", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു കുഞ്ഞു ചോദ്യം!",
        "രാവിലെ സൂര്യൻ ഉദിക്കുന്നത് ഏതു ദിക്കിലാണ്? കിഴക്ക്? പടിഞ്ഞാറ്?",
        "ശരിയുത്തരം കിഴക്ക്! സൂര്യൻ കിഴക്ക് ഉദിക്കും.",
        "ശബാഷ്! വൈകുന്നേരം സൂര്യൻ പടിഞ്ഞാറ് അസ്തമിക്കും."], "സൂര്യൻ ഉദിക്കുന്നത് എവിടെ? ☀️ കിഴക്ക്!", "സൂര്യൻ ഉദിക്കുന്നത്")
    D["KID062"] = colour("KID062", "നീല", "#3E7CC9",
                         [("book", "പുസ്തകം", "ഇതാ ഒരു പുസ്തകം. ഇതിന്റെ പുറംചട്ട നീല നിറമാണ്."),
                          ("water_glass", "വെള്ളം", "ഗ്ലാസിലെ വെള്ളവും ഇളം നീല നിറത്തിൽ കാണാം.")],
                         ["ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു നിറം പഠിക്കാം!",
                          "ഇതാണ് നീല നിറം. എല്ലാവരും പറഞ്ഞേ, നീല!",
                          "നീല! ആകാശത്തിന്റെ നിറവും നീലയാണ്!"],
                         "നീല നിറം 💙 ആകാശത്തിന്റെ നിറം!")
    D["KID063"] = story(
        "KID063", "moral_story", "താറാവും കോഴിയും",
        [("hen", "കോഴി", ["sad", "happy"]), ("duck", "താറാവ്", ["happy"])],
        [
            {"id": "intro", "type": "story_intro", "title": "താറാവും കോഴിയും", "background": "meadow",
             "characters": ["hen"], "positions": ["left"],
             "narration": "കുഞ്ഞുമക്കളേ, ഒരു കഥ കേൾക്കാം. ഒരു കോഴിക്ക് കുളത്തിന്റെ അക്കരെ പോകണമായിരുന്നു."},
            {"id": "sad", "type": "emotion_reveal", "asset": "hen", "emotion": "sad",
             "narration": "പക്ഷേ കോഴിക്ക് നീന്താൻ അറിയില്ല. കോഴിക്ക് സങ്കടമായി."},
            {"id": "duck", "type": "character_enter", "asset": "duck", "position": "right",
             "narration": "അപ്പോൾ ഒരു താറാവ് വന്നു."},
            {"id": "help", "type": "character_dialogue", "asset": "duck", "text": "ഞാൻ സഹായിക്കാം!",
             "narration": "താറാവ് പറഞ്ഞു: പേടിക്കേണ്ട, ഞാൻ സഹായിക്കാം!"},
            {"id": "boat", "type": "environment_transition", "background": "meadow",
             "props": [{"asset": "boat", "x": 0.2, "scale": 0.7}],
             "narration": "താറാവ് ഒരു കുഞ്ഞു വള്ളം കൊണ്ടുവന്നു. കോഴി വള്ളത്തിൽ കയറി."},
            {"id": "cross", "type": "character_move", "asset": "duck", "to": "finish", "style": "slow_walk",
             "narration": "താറാവ് വള്ളം തള്ളി, പതുക്കെ പതുക്കെ അക്കരെ എത്തി."},
            {"id": "happy", "type": "emotion_reveal", "asset": "hen", "emotion": "happy",
             "narration": "കോഴിക്ക് വലിയ സന്തോഷമായി. കോഴി താറാവിനോട് നന്ദി പറഞ്ഞു."},
        ],
        "കൂട്ടുകാരെ സഹായിക്കാം", "പൊന്നുമക്കളേ, കൂട്ടുകാർക്ക് ആവശ്യം വരുമ്പോൾ നമ്മൾ സഹായിക്കണം, കേട്ടോ!",
        "താറാവും കോഴിയും 🦆🐔 കൂട്ടുകാരെ സഹായിക്കാം!", "Help friends when they need it.", props=["boat"])
    D["KID064"] = english("KID064", "english_alphabet", "F", "Fish", "fish", "മീൻ", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു English അക്ഷരം പഠിക്കാം!",
        "ഇതാണ് F. എല്ലാവരും പറഞ്ഞേ, F!",
        "F for Fish. Fish.",
        "Fish എന്നാൽ മീൻ. മീൻ വെള്ളത്തിൽ നീന്തും.",
        "F for Fish! ഒന്നുകൂടി പറഞ്ഞേ. F for Fish! ശബാഷ്!"], "F for Fish 🐟 Fish എന്നാൽ മീൻ!")
    D["KID065"] = intro("KID065", "animals_birds", "crow", "കാക്ക", "കാ കാ", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമ്മുടെ മുറ്റത്തെ ഒരു പക്ഷിയെ പരിചയപ്പെടാം!",
        "ഇതാണ് കാക്ക. കാക്കയ്ക്ക് കറുപ്പ് നിറമാണ്.",
        "കാക്ക കാ കാ എന്ന് കരയും. കാക്ക വളരെ ബുദ്ധിയുള്ള പക്ഷിയാണ്.",
        "കാ കാ എന്ന് കരയുന്ന പക്ഷി ഏതാ? കാക്ക!",
        "ആഹാ, മിടുക്കർ! കാക്കയെ കണ്ടിട്ടുണ്ടോ?"], "കാക്ക 🐦 കാ കാ എന്ന് കരയുന്ന ബുദ്ധിയുള്ള പക്ഷി!", "character")
    D["KID066"] = intro("KID066", "fruits_vegetables", "pineapple", "കൈതച്ചക്ക", "മുകളിൽ ഇലകൾ", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു രസമുള്ള പഴം പരിചയപ്പെടാം!",
        "ഇതാണ് കൈതച്ചക്ക. ഇതിനെ പൈനാപ്പിൾ എന്നും പറയും.",
        "കൈതച്ചക്കയുടെ മുകളിൽ പച്ച ഇലകൾ ഉണ്ട്. ഉള്ളിൽ മഞ്ഞ, നല്ല മധുരം.",
        "മുകളിൽ ഇലകളുള്ള ഈ പഴം ഏതാ? കൈതച്ചക്ക!",
        "ആഹാ, മിടുക്കർ! കൈതച്ചക്ക ഇഷ്ടമാണോ?"], "കൈതച്ചക്ക 🍍 മുകളിൽ ഇലകളുള്ള മധുരമുള്ള പഴം!")
    D["KID067"] = guess("KID067", "monkey", "മരത്തിൽ ചാടിക്കളിക്കും", "കുരങ്ങൻ", [
        "ചക്കരക്കുട്ടികളേ, ഒരു കുഞ്ഞു ചോദ്യം! ഉത്തരം പറയാമോ?",
        "ഞാൻ മരത്തിൽ ചാടിക്കളിക്കും. എനിക്ക് നീണ്ട വാലുണ്ട്. പഴം എനിക്ക് ഇഷ്ടമാണ്. ഞാൻ ആരാ?",
        "ഉത്തരം കുരങ്ങൻ!",
        "ശബാഷ്! നിങ്ങൾ ശരിയായി പറഞ്ഞോ?"], "ഊഹിക്കാമോ? 🐒 മരത്തിൽ ചാടിക്കളിക്കുന്നത് ആരാ?")
    D["KID068"] = alphabet("KID068", "ഐ", "ഐസ്ക്രീം", "icecream",
                           "ഇതാ ഐസ്ക്രീം. തണുപ്പും മധുരവും ഉള്ള ഐസ്ക്രീം!",
                           "ഐ, ഐസ്ക്രീം! ഒന്നുകൂടി പറഞ്ഞേ. ഐ, ഐസ്ക്രീം! ശബാഷ്!",
                           "ഐ — ഐസ്ക്രീം 🍦 ഇന്നത്തെ അക്ഷരം 'ഐ'.")
    D["KID069"] = rhyme("KID069", "കുഞ്ഞിമീൻ", [("fish", "മീൻ"), ("fish", "നീന്താം"), ("boat", "വള്ളം")], [
        "കുഞ്ഞിമീനേ, കുഞ്ഞിമീനേ, എങ്ങോട്ടാ നീ പോണേ?",
        "പുഴയിലൂടെ നീന്തി നീന്തി, കൂട്ടുകാരെ കാണാൻ പോണേ.",
        "വള്ളം വരുമ്പോൾ ഒളിച്ചുകളിച്ച്, ചിരിച്ചു ചിരിച്ച് നീന്തും ഞാൻ."], "കുഞ്ഞിമീൻ പാട്ട് 🐟 കുട്ടികളോടൊപ്പം പാടാം!")
    D["KID070"] = shape("KID070", "rectangle", "ദീർഘചതുരം", "#5B8DEF", "book", "പുസ്തകം", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു ആകൃതി പഠിക്കാം!",
        "ഇതാണ് ദീർഘചതുരം. ഇതിന് നാല് വശങ്ങൾ ഉണ്ട്. എല്ലാവരും പറഞ്ഞേ, ദീർഘചതുരം!",
        "നോക്കൂ, നമ്മുടെ പുസ്തകവും ദീർഘചതുരം പോലെയാണ്.",
        "ദീർഘചതുരം! വാതിലും ജനലും ഇതുപോലെയാണ്."], "ദീർഘചതുരം ▭ നാല് വശങ്ങളുള്ള ആകൃതി!")
    D["KID071"] = habit("KID071", "മുതിർന്നവരെ ബഹുമാനിക്കാം", "girl", "മിന്നു", "flower", "സ്നേഹം", [
        "കുഞ്ഞുമക്കളേ, ഇതാ മിന്നുവും അമ്മയും.",
        "മിന്നു അമ്മയോട് സ്നേഹത്തോടെ പറഞ്ഞു: അമ്മേ, ഞാൻ സഹായിക്കാം!",
        "മിന്നു അമ്മയ്ക്ക് ഒരു പൂവ് സമ്മാനിച്ചു.",
        "വീട്ടിലെ മുതിർന്നവർ പറയുന്നത് മിന്നു ശ്രദ്ധിച്ചു കേൾക്കും.",
        "എല്ലാവർക്കും മിന്നുവിനെ വലിയ ഇഷ്ടമാണ്."],
        "അമ്മേ, ഞാൻ സഹായിക്കാം!", "മുതിർന്നവരെ ബഹുമാനിക്കാം",
        "പൊന്നുമക്കളേ, മുതിർന്നവരെ നമ്മൾ സ്നേഹിക്കണം, ബഹുമാനിക്കണം, കേട്ടോ!",
        "മുതിർന്നവരെ ബഹുമാനിക്കാം 🌸 കുഞ്ഞുങ്ങൾക്ക് നല്ലൊരു ശീലം.", extra_char=("amma", "അമ്മ"))
    D["KID072"] = counting("KID072", 10, "leaf", "ഇലകൾ", "ഇല",
                           "ഇതാ ഒരു പച്ച ഇല! മരത്തിൽ നിന്ന് വീണ ഇല.",
                           "പത്ത് ഇലകൾ എണ്ണാം 🍃 കുട്ടികളോടൊപ്പം പത്ത് വരെ എണ്ണൂ!")
    D["KID073"] = gk("KID073", "മഴ എവിടെ നിന്ന് വരുന്നു?", ["മേഘം", "മരം", "മല"], "cloud", "മേഘങ്ങളിൽ നിന്ന്", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു കുഞ്ഞു ചോദ്യം!",
        "മഴ എവിടെ നിന്നാണ് വരുന്നത്? മേഘം? മരം? മല?",
        "ശരിയുത്തരം മേഘം! മഴ മേഘങ്ങളിൽ നിന്നാണ് പെയ്യുന്നത്.",
        "ശബാഷ്! കറുത്ത മേഘങ്ങൾ വന്നാൽ മഴ വരും."], "മഴ എവിടെ നിന്ന്? ☁️ മേഘങ്ങളിൽ നിന്ന്!", "മഴ എവിടെ നിന്ന്?")
    D["KID074"] = colour("KID074", "പിങ്ക്", "#FF8FB1",
                         [("flower", "പൂവ്", "ഇതാ ഒരു പൂവ്. ഈ പൂവിന് പിങ്ക് നിറമാണ്."),
                          ("butterfly", "പൂമ്പാറ്റ", "പൂമ്പാറ്റയുടെ ചിറകിലും പിങ്ക് നിറം ഉണ്ട്!")],
                         ["ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു നിറം പഠിക്കാം!",
                          "ഇതാണ് പിങ്ക് നിറം. എല്ലാവരും പറഞ്ഞേ, പിങ്ക്!",
                          "പിങ്ക്! ആഹാ!! എന്തൊരു ഭംഗിയുള്ള നിറമാ, അല്ലേ കുട്ടികളേ?"],
                         "പിങ്ക് നിറം 🩷 പൂവും പൂമ്പാറ്റയും!")
    D["KID075"] = story(
        "KID075", "moral_story", "ഉറുമ്പുകളുടെ ഒത്തൊരുമ",
        [("ant", "ഉറുമ്പ്", ["sad", "happy"])],
        [
            {"id": "intro", "type": "story_intro", "title": "ഉറുമ്പുകളുടെ ഒത്തൊരുമ", "background": "meadow",
             "characters": ["ant"], "positions": ["left"], "props": [{"asset": "mango", "x": 1.4, "scale": 0.6}],
             "narration": "കുഞ്ഞുമക്കളേ, ഒരു കഥ കേൾക്കാം. ഒരു കുഞ്ഞ് ഉറുമ്പ് ഒരു വലിയ മാമ്പഴക്കഷണം കണ്ടു."},
            {"id": "try", "type": "character_dialogue", "asset": "ant", "text": "ഇത് എനിക്ക് പൊക്കാൻ പറ്റുന്നില്ല!",
             "narration": "ഉറുമ്പ് പൊക്കി നോക്കി. പക്ഷേ ഒറ്റയ്ക്ക് പൊക്കാൻ പറ്റിയില്ല."},
            {"id": "sad", "type": "emotion_reveal", "asset": "ant", "emotion": "sad",
             "narration": "ഉറുമ്പിന് സങ്കടമായി."},
            {"id": "friends", "type": "story_scene", "characters": ["ant"], "positions": ["left"],
             "caption": "കൂട്ടുകാരേ, വാ!", "narration": "അപ്പോൾ ഉറുമ്പ് കൂട്ടുകാരെ വിളിച്ചു. എല്ലാവരും ഓടി വന്നു."},
            {"id": "carry", "type": "character_move", "asset": "ant", "to": "right", "style": "slow_walk",
             "narration": "എല്ലാവരും ഒന്നിച്ച് പിടിച്ചു. പതുക്കെ പതുക്കെ മാമ്പഴം വീട്ടിലെത്തിച്ചു."},
            {"id": "happy", "type": "emotion_reveal", "asset": "ant", "emotion": "happy",
             "narration": "എല്ലാവരും ഒന്നിച്ച് മാമ്പഴം കഴിച്ചു. എന്ത് സന്തോഷം!"},
        ],
        "ഒത്തുപിടിച്ചാൽ ഏതു ജോലിയും എളുപ്പം", "പൊന്നുമക്കളേ, എല്ലാവരും ഒന്നിച്ചു ചേർന്നാൽ ഏതു ജോലിയും എളുപ്പമാകും, കേട്ടോ!",
        "ഉറുമ്പുകളുടെ ഒത്തൊരുമ 🐜 ഒത്തുപിടിച്ചാൽ മലയും പോരും!", "Working together makes hard work easy.",
        props=["mango"])
    D["KID076"] = english("KID076", "english_alphabet", "G", "Grapes", "grapes", "മുന്തിരി", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു English അക്ഷരം പഠിക്കാം!",
        "ഇതാണ് G. എല്ലാവരും പറഞ്ഞേ, G!",
        "G for Grapes. Grapes.",
        "Grapes എന്നാൽ മുന്തിരി. കുലകളായി ഉണ്ടാകുന്ന മധുരമുള്ള പഴം.",
        "G for Grapes! ഒന്നുകൂടി പറഞ്ഞേ. G for Grapes! ശബാഷ്!"], "G for Grapes 🍇 Grapes എന്നാൽ മുന്തിരി!")
    D["KID077"] = intro("KID077", "animals_birds", "peacock", "മയിൽ", "ഭംഗിയുള്ള പീലികൾ", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഭംഗിയുള്ള ഒരു പക്ഷിയെ പരിചയപ്പെടാം!",
        "ഇതാണ് മയിൽ. മയിൽ നമ്മുടെ ദേശീയ പക്ഷിയാണ്.",
        "മഴ വരുമ്പോൾ മയിൽ പീലി വിടർത്തി നൃത്തം ചെയ്യും.",
        "പീലി വിടർത്തി ആടുന്ന പക്ഷി ഏതാ? മയിൽ!",
        "ആഹാ, മിടുക്കർ! മയിലിനെ ഇഷ്ടമായോ?"], "മയിൽ 🦚 പീലി വിടർത്തി ആടുന്ന ദേശീയ പക്ഷി!")
    D["KID078"] = intro("KID078", "fruits_vegetables", "pumpkin", "മത്തങ്ങ", "വലിയ പച്ചക്കറി", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു വലിയ പച്ചക്കറി പരിചയപ്പെടാം!",
        "ഇതാണ് മത്തങ്ങ. മത്തങ്ങയ്ക്ക് ഓറഞ്ച് നിറമാണ്.",
        "അമ്മ മത്തങ്ങ കൊണ്ട് രുചിയുള്ള കറി ഉണ്ടാക്കും. എരിശ്ശേരി!",
        "ഉരുണ്ട് വലിയ ഈ പച്ചക്കറി ഏതാ? മത്തങ്ങ!",
        "ആഹാ, മിടുക്കർ! മത്തങ്ങക്കറി ഇഷ്ടമാണോ?"], "മത്തങ്ങ 🎃 ഉരുണ്ട് വലിയ പച്ചക്കറി!")
    D["KID079"] = guess("KID079", "hen", "രാവിലെ കൊക്കരക്കോ", "കോഴി", [
        "ചക്കരക്കുട്ടികളേ, ഒരു കുഞ്ഞു ചോദ്യം! ഉത്തരം പറയാമോ?",
        "തലയിൽ ചുവന്ന പൂവുണ്ട്. ഞാൻ മുട്ടയിടും. എന്റെ കൂട്ടുകാരൻ രാവിലെ കൊക്കരക്കോ എന്ന് കൂവും. ഞാൻ ആരാ?",
        "ഉത്തരം കോഴി!",
        "ശബാഷ്! നിങ്ങൾ ശരിയായി പറഞ്ഞോ?"], "ഊഹിക്കാമോ? 🐔 തലയിൽ ചുവന്ന പൂവുള്ള പക്ഷി!")
    D["KID080"] = alphabet("KID080", "ഒ", "ഒട്ടകം", "camel",
                           "ഇതാണ് ഒട്ടകം. ഒട്ടകത്തിന്റെ മുതുകിൽ പൂഞ്ഞ ഉണ്ട്. ഒട്ടകം മരുഭൂമിയിൽ ജീവിക്കും.",
                           "ഒ, ഒട്ടകം! ഒന്നുകൂടി പറഞ്ഞേ. ഒ, ഒട്ടകം! മിടുക്കർ!",
                           "ഒ — ഒട്ടകം 🐫 ഇന്നത്തെ അക്ഷരം 'ഒ'.")
    D["KID081"] = rhyme("KID081", "താറാവ് പാട്ട്", [("duck", "താറാവ്"), ("fish", "മീൻ"), ("duck", "ക്വാക്ക്")], [
        "താറാവമ്മ, താറാവമ്മ, കുളത്തിൽ നീന്തും താറാവമ്മ.",
        "മീനുകളോട് കഥകൾ പറഞ്ഞ്, വെള്ളത്തിൽ കളിക്കും താറാവമ്മ.",
        "ക്വാക്ക് ക്വാക്ക് എന്ന് പാടി, വീട്ടിലേക്ക് പോകും താറാവമ്മ."], "താറാവ് പാട്ട് 🦆 കുട്ടികളോടൊപ്പം പാടാം!")
    D["KID082"] = colour("KID082", "വെള്ള", "#F5F5F5",
                         [("rabbit", "മുയൽ", "ഇതാ നമ്മുടെ മുയൽ. മുയലിന് വെള്ള നിറമാണ്."),
                          ("cloud", "മേഘം", "ആകാശത്തെ മേഘങ്ങളും വെള്ള നിറമാണ്.")],
                         ["ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു നിറം പഠിക്കാം!",
                          "ഇതാണ് വെള്ള നിറം. എല്ലാവരും പറഞ്ഞേ, വെള്ള!",
                          "വെള്ള! പാലിന്റെ നിറവും വെള്ളയാണ്!"],
                         "വെള്ള നിറം 🤍 മുയലും മേഘവും!")
    D["KID083"] = habit("KID083", "കളിപ്പാട്ടം പങ്കുവയ്ക്കാം", "boy", "കണ്ണൻ", "ball", "പന്ത്", [
        "കുഞ്ഞുമക്കളേ, ഇതാ കണ്ണനും കൂട്ടുകാരി മിന്നുവും.",
        "കണ്ണൻ പറഞ്ഞു: മിന്നൂ, നമുക്ക് ഒന്നിച്ച് കളിക്കാം!",
        "കണ്ണന്റെ കയ്യിൽ ഒരു നിറമുള്ള പന്ത് ഉണ്ട്.",
        "കണ്ണൻ മിന്നുവിനും പന്ത് കൊടുത്തു. രണ്ടുപേരും ഒന്നിച്ചു കളിച്ചു.",
        "ഒന്നിച്ചു കളിച്ചപ്പോൾ ഇരട്ടി സന്തോഷം!"],
        "നമുക്ക് ഒന്നിച്ച് കളിക്കാം!", "കളിപ്പാട്ടങ്ങൾ പങ്കുവയ്ക്കാം",
        "പൊന്നുമക്കളേ, കളിപ്പാട്ടങ്ങൾ കൂട്ടുകാരുമായി പങ്കുവയ്ക്കണം, കേട്ടോ!",
        "കളിപ്പാട്ടം പങ്കുവയ്ക്കാം ⚽ ഒന്നിച്ചു കളിച്ചാൽ ഇരട്ടി സന്തോഷം!", extra_char=("girl", "മിന്നു"))
    D["KID084"] = alphabet("KID084", "ഈ", "ഈച്ച", "fly",
                           "ഇതാണ് ഈച്ച. ഈച്ച ഭക്ഷണത്തിൽ ഇരുന്നാൽ അസുഖം വരും. അതുകൊണ്ട് ഭക്ഷണം മൂടി വയ്ക്കണം.",
                           "ഈ, ഈച്ച! ഒന്നുകൂടി പറഞ്ഞേ. ഈ, ഈച്ച! മിടുക്കർ!",
                           "ഈ — ഈച്ച ഇന്നത്തെ അക്ഷരം 'ഈ'. ഭക്ഷണം മൂടി വയ്ക്കാനും ഓർമ്മിപ്പിക്കാം!")
    D["KID085"] = gk("KID085", "ഒരു വർഷത്തിൽ എത്ര മാസം?", ["പത്ത്", "പന്ത്രണ്ട്", "അഞ്ച്"], "star_badge", "പന്ത്രണ്ട് മാസം", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു കുഞ്ഞു ചോദ്യം!",
        "ഒരു വർഷത്തിൽ എത്ര മാസങ്ങൾ ഉണ്ട്? പത്ത്? പന്ത്രണ്ട്? അഞ്ച്?",
        "ശരിയുത്തരം പന്ത്രണ്ട്! ഒരു വർഷത്തിൽ പന്ത്രണ്ട് മാസം ഉണ്ട്.",
        "ശബാഷ്! ജനുവരി മുതൽ ഡിസംബർ വരെ പന്ത്രണ്ട് മാസം."], "ഒരു വർഷത്തിൽ എത്ര മാസം? 📆 പന്ത്രണ്ട്!", "എത്ര മാസം?")
    D["KID086"] = colour("KID086", "കറുപ്പ്", "#3B3F4A",
                         [("crow", "കാക്ക", "ഇതാ കാക്ക. കാക്കയ്ക്ക് കറുപ്പ് നിറമാണ്."),
                          ("pebble", "കല്ല്", "ഈ ചെറിയ കല്ലുകൾക്ക് ഇരുണ്ട ചാര നിറമാണ്. കറുപ്പിനോട് അടുത്ത നിറം.")],
                         ["ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു നിറം പഠിക്കാം!",
                          "ഇതാണ് കറുപ്പ് നിറം. എല്ലാവരും പറഞ്ഞേ, കറുപ്പ്!",
                          "കറുപ്പ്! നമ്മുടെ തലമുടിയുടെ നിറവും കറുപ്പാണ്!"],
                         "കറുപ്പ് നിറം 🖤 കാക്കയുടെ നിറം!")
    D["KID087"] = story(
        "KID087", "malayalam_story", "മീനുവിന്റെ മഴക്കാലം",
        [("girl", "മീനു", ["sad", "happy", "surprised"])],
        [
            {"id": "intro", "type": "story_intro", "title": "മീനുവിന്റെ മഴക്കാലം", "background": "meadow",
             "characters": ["girl"], "positions": ["left"],
             "narration": "കുഞ്ഞുമക്കളേ, ഒരു കഥ കേൾക്കാം. മീനു സ്കൂളിൽ നിന്ന് വീട്ടിലേക്ക് നടക്കുകയായിരുന്നു."},
            {"id": "cloud", "type": "environment_transition", "background": "meadow",
             "props": [{"asset": "cloud", "x": 1.6, "scale": 0.6}],
             "narration": "പെട്ടെന്ന് ആകാശത്ത് കറുത്ത മേഘങ്ങൾ വന്നു."},
            {"id": "oh", "type": "emotion_reveal", "asset": "girl", "emotion": "surprised",
             "narration": "അയ്യോ! മഴ വരുന്നു!"},
            {"id": "umbrella", "type": "character_dialogue", "asset": "girl", "text": "എന്റെ കുട എവിടെ?",
             "narration": "മീനു ബാഗ് തുറന്നു നോക്കി. അമ്മ ബാഗിൽ കുട വച്ചിരുന്നു!"},
            {"id": "prop", "type": "environment_transition", "background": "meadow",
             "props": [{"asset": "umbrella", "x": -0.8, "scale": 0.7}],
             "narration": "മീനു കുട നിവർത്തി."},
            {"id": "happy", "type": "emotion_reveal", "asset": "girl", "emotion": "happy",
             "narration": "മഴത്തുള്ളികൾ കുടയിൽ ടപ് ടപ് എന്ന് വീണു. മീനു പാട്ടും പാടി വീട്ടിലെത്തി."},
        ],
        "മഴക്കാലത്ത് കുട കയ്യിൽ കരുതാം", "പൊന്നുമക്കളേ, മഴക്കാലത്ത് പുറത്തു പോകുമ്പോൾ കുട കയ്യിൽ കരുതണം, കേട്ടോ!",
        "മീനുവിന്റെ മഴക്കാലം ☔ മഴക്കാലത്ത് കുട മറക്കല്ലേ!", "Carry an umbrella in the rainy season.",
        props=["cloud", "umbrella"])
    D["KID088"] = english("KID088", "english_alphabet", "H", "House", "house", "വീട്", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു English അക്ഷരം പഠിക്കാം!",
        "ഇതാണ് H. എല്ലാവരും പറഞ്ഞേ, H!",
        "H for House. House.",
        "House എന്നാൽ വീട്. നമ്മൾ എല്ലാവരും വീട്ടിൽ സന്തോഷത്തോടെ ജീവിക്കുന്നു.",
        "H for House! ഒന്നുകൂടി പറഞ്ഞേ. H for House! ശബാഷ്!"], "H for House 🏠 House എന്നാൽ വീട്!")
    D["KID089"] = intro("KID089", "animals_birds", "lion", "സിംഹം", "കാട്ടിലെ രാജാവ്", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് കാട്ടിലെ ഒരു മൃഗത്തെ പരിചയപ്പെടാം!",
        "ഇതാണ് സിംഹം. സിംഹത്തിന്റെ കഴുത്തിൽ നിറയെ രോമം ഉണ്ട്.",
        "സിംഹത്തെ കാട്ടിലെ രാജാവ് എന്ന് വിളിക്കും.",
        "കാട്ടിലെ രാജാവ് ആരാ? സിംഹം!",
        "ആഹാ, മിടുക്കർ! സിംഹത്തെ ചിത്രത്തിൽ കണ്ടിട്ടുണ്ടോ?"], "സിംഹം 🦁 കാട്ടിലെ രാജാവ്!", "character")
    D["KID090"] = intro("KID090", "fruits_vegetables", "apple", "ആപ്പിൾ", "ദിവസവും ഒരു പഴം", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു ചുവന്ന പഴം പരിചയപ്പെടാം!",
        "ഇതാണ് ആപ്പിൾ. ആപ്പിളിന് ചുവപ്പ് നിറമാണ്.",
        "ആപ്പിൾ കടിച്ചു കഴിക്കാൻ നല്ല രസമാണ്. പഴങ്ങൾ കഴിച്ചാൽ നല്ല ആരോഗ്യം കിട്ടും.",
        "ചുവന്ന ഈ പഴം ഏതാ? ആപ്പിൾ!",
        "ആഹാ, മിടുക്കർ! ആപ്പിൾ ഇഷ്ടമാണോ?"], "ആപ്പിൾ 🍎 ചുവന്ന രുചിയുള്ള പഴം!")
    D["KID091"] = gk("KID091", "ആപ്പിളിന്റെ നിറം ഏത്?", ["ചുവപ്പ്", "നീല", "കറുപ്പ്"], "apple", "ചുവപ്പ്", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു കുഞ്ഞു ചോദ്യം!",
        "ആപ്പിളിന്റെ നിറം ഏതാണ്? ചുവപ്പ്? നീല? കറുപ്പ്?",
        "ശരിയുത്തരം ചുവപ്പ്! ആപ്പിൾ ചുവപ്പാണ്.",
        "ശബാഷ്! പച്ച നിറത്തിലും ആപ്പിൾ ഉണ്ട് കേട്ടോ."], "ആപ്പിളിന്റെ നിറം ഏത്? 🍎 ചുവപ്പ്!", "നിറം ഏത്?")
    D["KID092"] = alphabet("KID092", "ഓ", "ഓടക്കുഴൽ", "flute",
                           "ഇതാണ് ഓടക്കുഴൽ. ഓടക്കുഴൽ ഊതിയാൽ മധുരമുള്ള പാട്ട് കേൾക്കാം.",
                           "ഓ, ഓടക്കുഴൽ! ഒന്നുകൂടി പറഞ്ഞേ. ഓ, ഓടക്കുഴൽ! ശബാഷ്!",
                           "ഓ — ഓടക്കുഴൽ 🎶 ഇന്നത്തെ അക്ഷരം 'ഓ'.")
    D["KID093"] = rhyme("KID093", "ഉറക്കുപാട്ട്", [("moon", "അമ്പിളി"), ("star_badge", "നക്ഷത്രം"), ("moon", "ഉറങ്ങാം")], [
        "ഉറങ്ങുറങ്ങെന്റെ പൊന്നുമോളേ, ഉറങ്ങുറങ്ങെന്റെ പൊന്നുമോനേ.",
        "അമ്പിളി വന്നു, നക്ഷത്രം വന്നു, കൂട്ടിന് കാറ്റും പതുക്കെ വന്നു.",
        "കണ്ണുകൾ പൂട്ടി ഉറങ്ങാം, നല്ല സ്വപ്നങ്ങൾ കാണാം."], "ഉറക്കുപാട്ട് 🌙 കുഞ്ഞുങ്ങളെ ഉറക്കാൻ ഒരു പാട്ട്.")
    D["KID094"] = english("KID094", "english_alphabet", "I", "Ice cream", "icecream", "ഐസ്ക്രീം", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു English അക്ഷരം പഠിക്കാം!",
        "ഇതാണ് I. എല്ലാവരും പറഞ്ഞേ, I!",
        "I for Ice cream. Ice cream.",
        "Ice cream എന്നാൽ ഐസ്ക്രീം. തണുപ്പും മധുരവും!",
        "I for Ice cream! ഒന്നുകൂടി പറഞ്ഞേ. I for Ice cream! ശബാഷ്!"], "I for Ice cream 🍦 കുട്ടികളോടൊപ്പം പറഞ്ഞു നോക്കൂ!")
    D["KID095"] = habit("KID095", "കളിപ്പാട്ടം തിരികെ വയ്ക്കാം", "girl", "മിന്നു", "book", "പുസ്തകം", [
        "കുഞ്ഞുമക്കളേ, ഇതാണ് മിന്നു. മിന്നു ഒരുപാട് നേരം കളിച്ചു.",
        "കളി കഴിഞ്ഞപ്പോൾ മിന്നു പറഞ്ഞു: ഇനി എല്ലാം അടുക്കി വയ്ക്കാം!",
        "പുസ്തകങ്ങളും കളിപ്പാട്ടങ്ങളും മിന്നു അവയുടെ സ്ഥലത്ത് വച്ചു.",
        "മുറി നല്ല വൃത്തിയായി.",
        "അമ്മ മിന്നുവിനെ അഭിനന്ദിച്ചു. മിന്നുവിന് സന്തോഷമായി."],
        "ഇനി എല്ലാം അടുക്കി വയ്ക്കാം!", "കളി കഴിഞ്ഞാൽ എല്ലാം അടുക്കി വയ്ക്കാം",
        "പൊന്നുമക്കളേ, കളി കഴിഞ്ഞാൽ കളിപ്പാട്ടങ്ങൾ അവയുടെ സ്ഥലത്ത് തിരികെ വയ്ക്കണം, കേട്ടോ!",
        "കളിപ്പാട്ടം തിരികെ വയ്ക്കാം 📚 വൃത്തിയുള്ള മുറി, സന്തോഷമുള്ള മനസ്സ്!")
    D["KID096"] = counting("KID096", 5, "orange", "ഓറഞ്ചുകൾ", "ഓറഞ്ച്",
                           "ഇതാ ഒരു ഓറഞ്ച്! ഉരുണ്ട, മധുരമുള്ള ഓറഞ്ച്.",
                           "അഞ്ച് ഓറഞ്ചുകൾ എണ്ണാം 🍊 കുട്ടികളോടൊപ്പം അഞ്ച് വരെ എണ്ണൂ!")
    D["KID097"] = gk("KID097", "രാത്രിയിൽ ആകാശത്ത് എന്ത്?", ["സൂര്യൻ", "അമ്പിളി"], "moon", "അമ്പിളിമാമൻ", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു കുഞ്ഞു ചോദ്യം!",
        "പകൽ ആകാശത്ത് സൂര്യൻ. രാത്രിയിൽ ആകാശത്ത് ആരാ വരുന്നത്? സൂര്യൻ? അമ്പിളി?",
        "ശരിയുത്തരം അമ്പിളിമാമൻ! രാത്രിയിൽ ചന്ദ്രനും നക്ഷത്രങ്ങളും വരും.",
        "ശബാഷ്! പകൽ സൂര്യൻ, രാത്രി അമ്പിളിമാമൻ."], "പകലും രാത്രിയും 🌞🌙 രാത്രിയിൽ അമ്പിളിമാമൻ!", "പകലും രാത്രിയും")
    D["KID098"] = english("KID098", "english_vocabulary", "M", "Moon", "moon", "ചന്ദ്രൻ", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് നമുക്ക് ഒരു English അക്ഷരം പഠിക്കാം!",
        "ഇതാണ് M. എല്ലാവരും പറഞ്ഞേ, M!",
        "M for Moon. Moon.",
        "Moon എന്നാൽ ചന്ദ്രൻ. നമ്മുടെ അമ്പിളിമാമൻ!",
        "M for Moon! ഒന്നുകൂടി പറഞ്ഞേ. M for Moon! ശബാഷ്!"], "M for Moon 🌙 Moon എന്നാൽ ചന്ദ്രൻ!")
    D["KID099"] = intro("KID099", "animals_birds", "cat", "പൂച്ച", "പാൽ ഇഷ്ടം", [
        "ചക്കരക്കുട്ടികളേ, ഇന്ന് ഒരു കുഞ്ഞു കൂട്ടുകാരിയെ പരിചയപ്പെടാം!",
        "ഇതാണ് പൂച്ച. പൂച്ച മ്യാവൂ എന്ന് കരയും.",
        "പൂച്ചയ്ക്ക് പാൽ കുടിക്കാൻ വലിയ ഇഷ്ടമാണ്. പൂച്ചയ്ക്ക് മീശയും ഉണ്ട്!",
        "മ്യാവൂ എന്ന് കരയുന്നത് ആരാ? പൂച്ച!",
        "ആഹാ, മിടുക്കർ! പൂച്ചക്കുട്ടിയെ ഇഷ്ടമായോ?"], "പൂച്ച 🐱 മ്യാവൂ എന്ന് കരയുന്ന കുഞ്ഞു കൂട്ടുകാരി!", "character")
    D["KID100"] = story(
        "KID100", "moral_story", "ആനക്കുട്ടന്റെ കൂട്ടുകാർ",
        [("elephant", "ആനക്കുട്ടൻ", ["sad", "happy"]), ("monkey", "കുരങ്ങൻ", ["happy"])],
        [
            {"id": "intro", "type": "story_intro", "title": "ആനക്കുട്ടന്റെ കൂട്ടുകാർ", "background": "forest",
             "characters": ["elephant"], "positions": ["left"],
             "narration": "കുഞ്ഞുമക്കളേ, നൂറാം ദിവസം ഒരു കഥ കേൾക്കാം. കാട്ടിൽ ഒരു ആനക്കുട്ടൻ ഉണ്ടായിരുന്നു."},
            {"id": "alone", "type": "emotion_reveal", "asset": "elephant", "emotion": "sad",
             "narration": "ആനക്കുട്ടന് കളിക്കാൻ കൂട്ടുകാർ ഇല്ലായിരുന്നു. ആനക്കുട്ടന് സങ്കടമായി."},
            {"id": "monkey", "type": "character_enter", "asset": "monkey", "position": "right",
             "narration": "അപ്പോൾ ഒരു കുരങ്ങൻ മരത്തിൽ നിന്ന് ചാടി വന്നു."},
            {"id": "ask", "type": "character_dialogue", "asset": "monkey", "text": "എനിക്ക് മാമ്പഴം വേണം!",
             "narration": "കുരങ്ങൻ പറഞ്ഞു: ഉയരത്തിലെ മാമ്പഴം എനിക്ക് കിട്ടുന്നില്ല!"},
            {"id": "help", "type": "character_dialogue", "asset": "elephant", "text": "ഞാൻ സഹായിക്കാം!",
             "narration": "ആനക്കുട്ടൻ തുമ്പിക്കൈ നീട്ടി മാമ്പഴം പറിച്ചു കൊടുത്തു."},
            {"id": "happy", "type": "emotion_reveal", "asset": "elephant", "emotion": "happy",
             "narration": "കുരങ്ങൻ നന്ദി പറഞ്ഞു. അന്നു മുതൽ അവർ നല്ല കൂട്ടുകാരായി."},
            {"id": "play", "type": "story_scene", "characters": ["elephant", "monkey"], "caption": "നല്ല കൂട്ടുകാർ!",
             "narration": "ഇപ്പോൾ ആനക്കുട്ടനും കുരങ്ങനും എന്നും ഒന്നിച്ചു കളിക്കും."},
        ],
        "സഹായിക്കുന്നവർക്ക് ധാരാളം കൂട്ടുകാർ", "പൊന്നുമക്കളേ, മറ്റുള്ളവരെ സഹായിച്ചാൽ നമുക്ക് ധാരാളം കൂട്ടുകാർ ഉണ്ടാകും, കേട്ടോ!",
        "ആനക്കുട്ടന്റെ കൂട്ടുകാർ 🐘🐒 സഹായിക്കുന്നവർക്ക് ധാരാളം കൂട്ടുകാർ! നൂറാം ദിവസത്തെ കഥ.",
        "Helping others brings friends.")
    return D


def dedupe_key(text: str) -> str:
    norm = unicodedata.normalize("NFC", text).lower()
    norm = "".join(ch for ch in norm if ch.isalnum() or unicodedata.category(ch).startswith("M"))
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:12]


def main():
    plan = days()
    queue = load_json(QUEUE_FILE)
    items = {i["id"]: i for i in queue["queue"]}
    keep = {"KID001", "KID002", "KID003", "KID005", "KID008", "KID009"}
    new_queue = []
    for n in range(1, 101):
        qid = f"KID{n:03d}"
        if qid in keep:
            new_queue.append(items[qid])
            continue
        sb = plan[qid]
        sb["episode"] = n
        old = items.get(qid, {})
        entry = {"id": qid, "series": SERIES[sb["category"]], "category": sb["category"], "episode": n,
                 "topic": sb["topic"], "topic_en": sb["learning_objective"], "template": sb["template"],
                 "dedupe_key": dedupe_key(sb["category"] + sb["topic"]), "status": "pending"}
        if old.get("status") in ("published", "verification_pending", "processing"):
            raise SystemExit(f"{qid} is {old['status']} - refusing to replace it")
        if old.get("history"):
            entry["history"] = old["history"] + [{"at": "rebuild", "to": "pending", "run": "build_100_days"}]
        new_queue.append(entry)
    queue["queue"] = new_queue
    # write queue first (validator checks storyboards against it)
    write_json(QUEUE_FILE, queue)

    problems = []
    lines = ["# കുഞ്ഞുങ്ങൾക്കായി — 100 days", "",
             "Each day: ID, category, title, then the narration line by line. Days 1, 2, 3, 5, 8, 9 were made earlier.", ""]
    for n in range(1, 101):
        qid = f"KID{n:03d}"
        if qid in keep:
            lines.append(f"## Day {n} — {qid} — {items[qid]['topic']} (already made)\n")
            continue
        sb = plan[qid]
        for old in (ROOT / "storyboards").glob(f"{qid}*.json"):
            old.unlink()
        path = ROOT / "storyboards" / f"{qid}.json"
        write_json(path, sb)
        rep = validate_storyboard(sb)
        if rep.errors:
            problems.append((qid, rep.errors))
        lines.append(f"## Day {n} — {qid} — {sb['title']}  ({sb['category']})")
        for s in sb["scenes"]:
            lines.append(f"- {s['narration']}")
        lines.append(f"- *Caption:* {sb['facebook']['caption']}")
        lines.append("")
    (ROOT / "docs" / "100_DAYS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if problems:
        for qid, errs in problems:
            print(qid)
            for e in errs:
                print("   ", e)
        raise SystemExit(f"{len(problems)} storyboard(s) invalid")
    print(f"OK: {len(plan)} storyboards written, queue has {len(new_queue)} days, review sheet docs/100_DAYS.md")


if __name__ == "__main__":
    main()
