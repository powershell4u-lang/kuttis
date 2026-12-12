"""Generate publishing_queue.json with 100 unique topics across all 13 categories.

    python tools/generate_initial_queue.py            # writes publishing_queue.json (refuses to overwrite)
    python tools/generate_initial_queue.py --force

Re-running with --force resets statuses, so only use it before real publishing starts.
KID001-KID003 are the proof-of-concept videos, the rest are interleaved across categories.
"""
import argparse
import hashlib
import itertools
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TEMPLATE = {
    "malayalam_story": "moral_story", "moral_story": "moral_story", "malayalam_alphabet": "malayalam_alphabet",
    "english_alphabet": "english_vocabulary", "english_vocabulary": "english_vocabulary",
    "numbers_counting": "counting_lesson", "fruits_vegetables": "animal_intro", "animals_birds": "animal_intro",
    "colors_shapes": "colors_shapes", "good_habits": "good_habit", "general_knowledge": "guess_quiz",
    "quiz": "guess_quiz", "rhyme": "nursery_rhyme",
}
SERIES = {
    "malayalam_story": "കുഞ്ഞിക്കഥകൾ", "moral_story": "നല്ല കഥകൾ", "malayalam_alphabet": "അക്ഷരമാല",
    "english_alphabet": "ABC", "english_vocabulary": "English Words", "numbers_counting": "എണ്ണാം",
    "fruits_vegetables": "പഴങ്ങളും പച്ചക്കറികളും", "animals_birds": "മൃഗങ്ങളും പക്ഷികളും",
    "colors_shapes": "നിറങ്ങളും ആകൃതികളും", "good_habits": "നല്ല ശീലങ്ങൾ", "general_knowledge": "അറിവുകൾ",
    "quiz": "ഊഹിക്കാമോ?", "rhyme": "പാട്ടുകൾ",
}

TOPICS = {
    "malayalam_alphabet": [
        ("അ — അമ്മ", "A: Amma (mother)"), ("ആ — ആന", "Aa: Aana (elephant)"), ("ഇ — ഇല", "I: Ila (leaf)"),
        ("ഈ — ഈച്ച", "Ee: Eecha (fly)"), ("ഉ — ഉമ്മ", "U: Umma (kiss)"), ("ഊ — ഊഞ്ഞാൽ", "Oo: Oonjal (swing)"),
        ("ഋ — ഋഷി", "Ru: Rishi (sage)"), ("എ — എലി", "E: Eli (mouse)"), ("ഏ — ഏണി", "Ae: Eni (ladder)"),
        ("ഐ — ഐസ്", "Ai: Ice")],
    "numbers_counting": [
        ("അഞ്ച് മാമ്പഴങ്ങൾ എണ്ണാം", "Count five mangoes"), ("മൂന്ന് പൂക്കൾ എണ്ണാം", "Count three flowers"),
        ("നാല് ബലൂണുകൾ എണ്ണാം", "Count four balloons"), ("ആറ് ചിത്രശലഭങ്ങൾ എണ്ണാം", "Count six butterflies"),
        ("ഏഴ് നക്ഷത്രങ്ങൾ എണ്ണാം", "Count seven stars"), ("എട്ട് ആപ്പിളുകൾ എണ്ണാം", "Count eight apples"),
        ("ഒമ്പത് പന്തുകൾ എണ്ണാം", "Count nine balls"), ("പത്ത് വിരലുകൾ എണ്ണാം", "Count ten fingers"),
        ("ഒന്ന് മുതൽ പത്ത് വരെ", "One to ten"), ("രണ്ട് കണ്ണുകൾ രണ്ട് കൈകൾ", "Two eyes, two hands")],
    "moral_story": [
        ("മുയലും ആമയും", "The Hare and the Tortoise"), ("സത്യം പറഞ്ഞ കുട്ടി", "The child who told the truth"),
        ("പങ്കുവയ്ക്കുന്ന അപ്പുക്കുട്ടൻ", "Appukkuttan who shared"), ("അത്യാഗ്രഹിയായ നായ", "The greedy dog"),
        ("ഒത്തുപിടിച്ചാൽ മലയും പോരും", "Together we can do anything"), ("പൊൻമുട്ടയിടുന്ന താറാവ്", "The golden egg duck"),
        ("അഹങ്കാരിയായ മയിൽ", "The proud peacock"), ("കൂട്ടുകാരെ സഹായിച്ച മിന്നു", "Minnu who helped her friends")],
    "malayalam_story": [
        ("കാക്കയും കുടത്തിലെ വെള്ളവും", "The Crow and the Pitcher"), ("സിംഹവും എലിയും", "The Lion and the Mouse"),
        ("ഉറുമ്പും പ്രാവും", "The Ant and the Dove"), ("കുറുക്കനും മുന്തിരിയും", "The Fox and the Grapes"),
        ("ആനക്കുട്ടനും കുരുവിയും", "The baby elephant and the sparrow"), ("മീനുവിന്റെ മഴക്കാലം", "Meenu's rainy day"),
        ("കുട്ടിക്കുരങ്ങനും മാമ്പഴവും", "The little monkey and the mango"), ("ചിന്നുവും ചിത്രശലഭവും", "Chinnu and the butterfly")],
    "english_alphabet": [
        ("A for Apple — ആപ്പിൾ", "A for Apple"), ("B for Ball — പന്ത്", "B for Ball"), ("C for Cat — പൂച്ച", "C for Cat"),
        ("D for Dog — നായ", "D for Dog"), ("E for Elephant — ആന", "E for Elephant"), ("F for Fish — മീൻ", "F for Fish")],
    "fruits_vegetables": [
        ("വാഴപ്പഴം", "Banana"), ("ആപ്പിൾ", "Apple"), ("ഓറഞ്ച്", "Orange"), ("തക്കാളി", "Tomato"),
        ("കാരറ്റ്", "Carrot"), ("വെണ്ടയ്ക്ക", "Okra"), ("മത്തങ്ങ", "Pumpkin"), ("പൈനാപ്പിൾ", "Pineapple")],
    "animals_birds": [
        ("ആന", "Elephant"), ("സിംഹം", "Lion"), ("പശു", "Cow"), ("തത്ത", "Parrot"), ("മയിൽ", "Peacock"),
        ("കാക്ക", "Crow"), ("പൂച്ച", "Cat"), ("നായ", "Dog"), ("താറാവ്", "Duck"), ("കുരങ്ങൻ", "Monkey")],
    "colors_shapes": [
        ("ചുവപ്പ് നിറം", "Red"), ("മഞ്ഞ നിറം", "Yellow"), ("നീല നിറം", "Blue"), ("പച്ച നിറം", "Green"),
        ("വൃത്തം", "Circle"), ("ചതുരം", "Square"), ("ത്രികോണം", "Triangle"), ("നക്ഷത്രം", "Star")],
    "good_habits": [
        ("രാവിലെ പല്ല് തേക്കാം", "Brush teeth in the morning"), ("കൈ കഴുകാം", "Wash hands"),
        ("നന്ദി പറയാം", "Say thank you"), ("കളിപ്പാട്ടങ്ങൾ പങ്കുവയ്ക്കാം", "Share toys"),
        ("വെള്ളം കുടിക്കാം", "Drink water"), ("നേരത്തെ ഉറങ്ങാം", "Sleep early"),
        ("മുതിർന്നവരെ ബഹുമാനിക്കാം", "Respect elders"), ("കളിപ്പാട്ടം തിരികെ വയ്ക്കാം", "Put toys back")],
    "general_knowledge": [
        ("ഒരാഴ്ചയിൽ എത്ര ദിവസം?", "Days in a week"), ("സൂര്യൻ എപ്പോൾ ഉദിക്കും?", "When does the sun rise"),
        ("മഴ എവിടെ നിന്ന് വരുന്നു?", "Where does rain come from"), ("നമ്മുടെ ദേശീയ പക്ഷി ഏത്?", "National bird"),
        ("വർഷത്തിൽ എത്ര മാസങ്ങൾ?", "Months in a year"), ("പകലും രാത്രിയും", "Day and night")],
    "quiz": [
        ("ഈ മൃഗം ഏത്? ആന", "Guess the animal: elephant"), ("ഈ പഴം ഏത്? മാമ്പഴം", "Guess the fruit: mango"),
        ("ഈ പക്ഷി ഏത്? തത്ത", "Guess the bird: parrot"), ("ഈ നിറം ഏത്? മഞ്ഞ", "Guess the colour: yellow"),
        ("ഈ ആകൃതി ഏത്? നക്ഷത്രം", "Guess the shape: star"), ("ഈ പച്ചക്കറി ഏത്? കാരറ്റ്", "Guess the vegetable: carrot")],
    "rhyme": [
        ("ചെറിയ പൂമ്പാറ്റ", "Little butterfly (original)"), ("മഴത്തുള്ളി പാട്ട്", "Raindrop song (original)"),
        ("ആനപ്പാട്ട്", "Elephant song (original)"), ("തത്തമ്മപ്പാട്ട്", "Parrot song (original)"),
        ("അമ്പിളിമാമൻ", "Moon song (original)"), ("ഉറക്കുപാട്ട്", "Lullaby (original)")],
    "english_vocabulary": [
        ("Red, Blue, Green — നിറങ്ങൾ ഇംഗ്ലീഷിൽ", "Colours in English"), ("Mother, Father — ബന്ധങ്ങൾ", "Family words"),
        ("Eyes, Nose, Ears — ശരീരഭാഗങ്ങൾ", "Body parts"), ("Cat, Dog, Cow — മൃഗങ്ങൾ", "Animals in English"),
        ("Sun, Moon, Star — ആകാശം", "Sky words"), ("Good morning — ഗുഡ് മോർണിംഗ്", "Greetings")],
}

FIXED_FIRST = [("malayalam_alphabet", 0), ("numbers_counting", 0), ("moral_story", 0)]


def dedupe_key(text: str) -> str:
    norm = unicodedata.normalize("NFC", text).lower()
    norm = "".join(ch for ch in norm if ch.isalnum() or unicodedata.category(ch).startswith("M"))
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:12]


def build():
    pools = {c: list(enumerate(v)) for c, v in TOPICS.items()}
    ordered = []
    for cat, idx in FIXED_FIRST:
        ordered.append((cat, idx))
        pools[cat] = [p for p in pools[cat] if p[0] != idx]
    cats = list(TOPICS)
    while any(pools.values()):
        for cat in cats:
            if pools[cat]:
                ordered.append((cat, pools[cat].pop(0)[0]))
    queue, episodes, seen = [], {}, set()
    for n, (cat, idx) in enumerate(ordered, 1):
        ml, en = TOPICS[cat][idx]
        key = dedupe_key(cat + ml)
        assert key not in seen, f"duplicate topic {ml}"
        seen.add(key)
        episodes[cat] = episodes.get(cat, 0) + 1
        queue.append({
            "id": f"KID{n:03d}", "series": SERIES[cat], "category": cat, "episode": idx + 1,
            "topic": ml, "topic_en": en, "template": TEMPLATE[cat], "dedupe_key": key, "status": "pending",
        })
    return {"schema_version": "1.0", "project": "magix-kids-engine", "page": "കുഞ്ഞുങ്ങൾക്കായി", "queue": queue}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    out = ROOT / "publishing_queue.json"
    if out.exists() and not args.force:
        sys.exit("publishing_queue.json exists. Use --force only before publishing starts.")
    data = build()
    assert len(data["queue"]) == 100, len(data["queue"])
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    counts = {}
    for i in data["queue"]:
        counts[i["category"]] = counts.get(i["category"], 0) + 1
    print("Wrote", out, "with", len(data["queue"]), "topics")
    for c, n in sorted(counts.items()):
        print(f"  {c:<20} {n}")


if __name__ == "__main__":
    main()
