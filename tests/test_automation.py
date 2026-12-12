"""Make.com reply handling and the AI director (Gemini is faked; no network)."""
import json

import pytest

from kids import director as d
from kids import handoff as h
from kids import queue as q
from kids.config import ROOT, load_json


def test_parse_published_reply():
    r = h.parse_reply(200, '{"status":"published","video_id":"1234567890"}')
    assert r == {"status": "published", "video_id": "1234567890", "reel_url": ""}


def test_parse_failed_reply():
    assert h.parse_reply(500, '{"status":"failed","error":"permission"}')["status"] == "failed"


@pytest.mark.parametrize("body", ["Accepted", "", '{"status":"published"}', '{"status":"published","video_id":"abc"}', "[]"])
def test_unusable_replies_stay_unknown(body):
    assert h.parse_reply(200, body)["status"] == "unknown"


@pytest.fixture
def local_queue(tmp_path, monkeypatch):
    qfile = tmp_path / "queue.json"
    data = load_json(ROOT / "publishing_queue.json")
    for i in data["queue"]:
        i["status"] = "published" if i["id"] in ("KID001", "KID002", "KID003") else "pending"
        if i["status"] == "published":
            i["facebook_video_id"] = "1"
    qfile.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    sbdir = tmp_path / "storyboards"
    sbdir.mkdir()
    for mod in (q, d):
        monkeypatch.setattr(mod, "QUEUE_FILE", qfile)
    monkeypatch.setattr(q, "load_queue", lambda path=qfile: load_json(qfile))
    monkeypatch.setattr(q, "RECEIPT_DIR", tmp_path / "receipts")
    monkeypatch.setattr(d, "storyboard_path", lambda qid: sbdir / f"{qid}.json")
    monkeypatch.setattr(d, "validate_storyboard", lambda sb: __import__("kids.validate", fromlist=["x"]).validate_storyboard(sb, queue_file=qfile))
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("KIDS_USE_GEMINI", "true")
    return qfile, sbdir


def test_prepared_mode_never_invents_storyboards(local_queue, monkeypatch):
    """Default mode: a topic without a prepared storyboard is skipped, not failed, and Gemini is not called."""
    qfile, sbdir = local_queue
    monkeypatch.delenv("KIDS_USE_GEMINI")
    monkeypatch.setattr(d, "gemini", lambda *a: pytest.fail("Gemini must not be called"))
    item = [i for i in load_json(qfile)["queue"] if i["status"] == "pending"][1]
    sb = dict(load_json(ROOT / "storyboards" / "KID002_counting_mangoes.json"), queue_id=item["id"],
              topic=item["topic"], category=item["category"], template=item["template"])
    (sbdir / f"{item['id']}.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
    path = d.plan(push=False)
    assert path.endswith(f"{item['id']}.json")
    first = [i for i in load_json(qfile)["queue"] if i["status"] == "pending"][0]
    assert first["id"] != item["id"] and first["status"] == "pending"      # skipped one untouched


def test_plan_skips_topics_without_illustrations(local_queue, monkeypatch):
    qfile, sbdir = local_queue
    answers = iter([json.dumps({"unsupported": "elephant"})])
    monkeypatch.setattr(d, "gemini", lambda prompt, key, model: next(answers))
    # second pending topic (KID005 flowers) gets a valid storyboard adapted from the counting sample
    sample = load_json(ROOT / "storyboards" / "KID002_counting_mangoes.json")
    nxt = [i for i in load_json(qfile)["queue"] if i["status"] == "pending"][1]
    sb = dict(sample, queue_id=nxt["id"], topic=nxt["topic"], category=nxt["category"], template=nxt["template"])
    answers = iter([json.dumps({"unsupported": "elephant"}), json.dumps(sb, ensure_ascii=False)])
    monkeypatch.setattr(d, "gemini", lambda prompt, key, model: next(answers))
    path = d.plan(push=False)
    first = [i for i in load_json(qfile)["queue"] if i["id"] == "KID004"][0]
    assert first["status"] == "failed" and "needs illustrations" in first["recovery_reason"]
    assert path and path.endswith(f"{nxt['id']}.json")


def test_gemini_outage_stops_without_skipping(local_queue, monkeypatch):
    qfile, _ = local_queue

    def down(prompt, key, model):
        raise d.GeminiUnavailable("Gemini HTTP 404 (model x): retired")
    monkeypatch.setattr(d, "gemini", down)
    with pytest.raises(SystemExit, match="not usable"):
        d.plan(push=False)
    statuses = {i["id"]: i["status"] for i in load_json(qfile)["queue"]}
    assert statuses["KID004"] == "pending" and statuses["KID005"] == "pending"


def test_director_sends_errors_back(local_queue, monkeypatch):
    qfile, _ = local_queue
    item = [i for i in load_json(qfile)["queue"] if i["id"] == "KID005"][0]
    good = dict(load_json(ROOT / "storyboards" / "KID002_counting_mangoes.json"),
                queue_id=item["id"], topic=item["topic"], category=item["category"], template=item["template"])
    bad = dict(good, scenes=[s for s in good["scenes"] if s["type"] != "kids_outro"])
    prompts = []
    answers = iter([json.dumps(bad, ensure_ascii=False), json.dumps(good, ensure_ascii=False)])

    def fake(prompt, key, model):
        prompts.append(prompt)
        return next(answers)
    monkeypatch.setattr(d, "gemini", fake)
    out = d.direct(item, "k", "m")
    assert "storyboard" in out
    assert "REJECTED BY THE VALIDATOR" in prompts[1] and "kids_outro" in prompts[1]


def test_validator_rejects_wrong_picture_for_subject():
    from kids.validate import validate_storyboard
    sb = load_json(ROOT / "storyboards" / "KID002_counting_mangoes.json")
    sb["assets"][0].update(id="elephant_asset", kind="object", prompt="cute cartoon elephant, no text", procedural="trophy")
    for s in sb["scenes"]:
        if s.get("asset") == "mango" or s.get("hero") == "mango":
            s["asset" if "asset" in s else "hero"] = "elephant_asset"
    assert any("shows trophy" in e for e in validate_storyboard(sb).errors)


@pytest.mark.parametrize("bad", ["చక్కరక్కుట్టికళే, നമുക്ക് എണ്ണാം!", "നോക്കൂ, എത്ര güzel പൂക്കൾ!", "நாம் എണ്ണാം"])
def test_validator_rejects_foreign_script(bad):
    from kids.validate import validate_storyboard
    sb = load_json(ROOT / "storyboards" / "KID002_counting_mangoes.json")
    sb["scenes"][1]["narration"] = bad
    assert any("Malayalam script only" in e for e in validate_storyboard(sb).errors)


@pytest.mark.parametrize("bad,expect", [
    ("നാളെ വീണ്ടും കാണാം ട്ടോ!", "കേട്ടോ"), ("പൂക്കൾ എണ്ണാംട്ടോ.", "കേട്ടോ"), ("ശഭാഷ്!", "ശബാഷ്")])
def test_house_style_rules(bad, expect):
    from kids.validate import validate_storyboard
    sb = load_json(ROOT / "storyboards" / "KID002_counting_mangoes.json")
    sb["scenes"][1]["narration"] = bad
    assert any(expect in e for e in validate_storyboard(sb).errors)


def test_house_style_accepts_kettto():
    from kids.validate import validate_storyboard
    sb = load_json(ROOT / "storyboards" / "KID002_counting_mangoes.json")
    sb["scenes"][1]["narration"] = "നാളെ വീണ്ടും കാണാം കേട്ടോ! ശബാഷ്!"
    assert not [e for e in validate_storyboard(sb).errors if "കേട്ടോ" in e or "ശബാഷ്" in e]


def test_validator_allows_latin_in_english_lessons():
    from kids.validate import _foreign_script
    assert _foreign_script("Apple. ആപ്പിൾ എന്നാൽ ഒരു പഴം.", allow_latin=True) is None


def test_validator_rejects_unknown_illustration():
    from kids.validate import validate_storyboard
    sb = load_json(ROOT / "storyboards" / "KID002_counting_mangoes.json")
    sb["assets"][0]["procedural"] = "giraffe"          # no giraffe drawing exists
    assert any("no offline illustration" in e for e in validate_storyboard(sb).errors)
