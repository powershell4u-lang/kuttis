"""Unit tests that run without Manim, network or Facebook."""
import copy
import json
from pathlib import Path

import pytest

from kids import queue as q
from kids.config import ROOT, load_json
from kids.narration import resolve_beats
from kids.validate import validate_storyboard

BOARDS = sorted((ROOT / "storyboards").glob("*.json"))


@pytest.mark.parametrize("path", BOARDS, ids=[p.stem for p in BOARDS])
def test_sample_storyboards_valid(path):
    rep = validate_storyboard(load_json(path))
    assert rep.errors == []


def board():
    return load_json(ROOT / "storyboards" / "KID003_moral_hare_tortoise.json")


def errors_for(mutator):
    sb = board()
    mutator(sb)
    return validate_storyboard(sb).errors


def test_rejects_unknown_component():
    assert any("unsupported type" in e for e in errors_for(lambda sb: sb["scenes"][1].update(type="python_code")))


def test_rejects_undeclared_asset():
    assert any("unknown asset" in e for e in errors_for(lambda sb: sb["scenes"][1].update(asset="lion")))


def test_rejects_offstage_character():
    def m(sb):
        sb["scenes"][0]["characters"] = ["tortoise"]
        sb["scenes"][0]["positions"] = ["center"]
    assert any("not on stage" in e for e in errors_for(m))


def test_rejects_undeclared_variant():
    # rabbit declares sleepy and sad only; 'surprised' must be rejected before rendering
    def m(sb):
        next(s for s in sb["scenes"] if s["id"] == "rabbit_sleeps")["emotion"] = "surprised"
    assert any("must declare variant" in e for e in errors_for(m))


def test_rejects_long_screen_text():
    assert any("exceeds on-screen limit" in e for e in errors_for(lambda sb: sb["scenes"][1].update(text="അ" * 60)))


def test_rejects_wrong_sequence():
    def m(sb):
        sb["scenes"] = [s for s in sb["scenes"] if s["type"] != "moral_message"]
    assert any("sequence" in e for e in errors_for(m))


def test_rejects_unsafe_word():
    assert any("blocked" in e for e in errors_for(lambda sb: sb["scenes"][1].update(narration="ഒരു പ്രേതം വന്നു")))


def test_rejects_queue_mismatch():
    assert any("differs from queue" in e for e in errors_for(lambda sb: sb.update(topic="മറ്റൊരു കഥ")))


def test_counting_sync_length():
    sb = load_json(ROOT / "storyboards" / "KID002_counting_mangoes.json")
    sb["scenes"][2]["sync"] = sb["scenes"][2]["sync"][:3]
    assert any("sync must list exactly" in e for e in validate_storyboard(sb).errors)


def test_beats_match_spoken_words():
    words = [{"text": t, "start": i * 0.5, "end": i * 0.5 + 0.4}
             for i, t in enumerate(["നമുക്ക്", "എണ്ണാം.", "ഒന്ന്,", "രണ്ട്,", "മൂന്ന്"])]
    assert resolve_beats({"sync": ["ഒന്ന്", "രണ്ട്", "മൂന്ന്"]}, words, 0, 3) == [1.0, 1.5, 2.0]


def test_lexicon_whole_words_only():
    from kids.narration import apply_lexicon
    lex = {"നാല്": "നാലു", "മാമ്പഴം": "മാംപഴം"}
    assert apply_lexicon("ഒന്ന്, നാല്, അഞ്ച്.", lex) == "ഒന്ന്, നാലു, അഞ്ച്."
    assert apply_lexicon("നാല്പത്", lex) == "നാല്പത്"            # part of a longer word: untouched
    assert apply_lexicon("മധുരമുള്ള മാമ്പഴം!", lex) == "മധുരമുള്ള മാംപഴം!"


def test_counting_sync_follows_respelling(monkeypatch):
    from kids import narration
    monkeypatch.setattr(narration, "_lexicon", lambda: {"നാല്": "നാലു"})
    words = [{"text": t, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, t in enumerate(["മൂന്ന്,", "നാലു,", "അഞ്ച്"])]
    assert resolve_beats({"sync": ["മൂന്ന്", "നാല്", "അഞ്ച്"]}, words, 0, 2) == [0.0, 0.5, 1.0]


def test_counting_cadence_full_stops():
    from kids.narration import counting_cadence
    sync = ["ഒന്ന്", "രണ്ട്", "മൂന്ന്", "നാല്", "അഞ്ച്"]
    assert counting_cadence("നമുക്ക് എണ്ണാം. ഒന്ന്, രണ്ട്, മൂന്ന്, നാല്, അഞ്ച്.", sync) == \
        "നമുക്ക് എണ്ണാം. ഒന്ന്. രണ്ട്. മൂന്ന്. നാല്. അഞ്ച്."
    assert counting_cadence("ആഹാ, ഒന്ന്, രണ്ട്!", ["ഒന്ന്", "രണ്ട്"]) == "ആഹാ, ഒന്ന്. രണ്ട്!"
    assert counting_cadence("ഒന്നിച്ച്, എണ്ണാം", ["ഒന്ന്"]) == "ഒന്നിച്ച്, എണ്ണാം"      # other words untouched


def test_split_phrases():
    from kids.narration import split_phrases
    assert split_phrases("നമുക്ക് എണ്ണാം. ഒന്ന്, രണ്ട്, മൂന്ന്!") == ["നമുക്ക് എണ്ണാം.", "ഒന്ന്,", "രണ്ട്,", "മൂന്ന്!"]


def test_phrase_mode_gives_exact_counting_beats(tmp_path, monkeypatch):
    """A voice without word timings: counting scenes are spoken phrase by phrase and the beats
    land exactly on each phrase start."""
    import numpy as np
    import soundfile as sf
    from kids import narration, tts

    class FakeVoice(tts.TTSProvider):
        name, extension, word_timing = "fake", "wav", False

        def synthesize(self, text, out_path, speed):
            n = int(0.1 * narration.SR * max(1, len(text) // 4))
            sf.write(out_path, np.full(n, 0.3, np.float32), narration.SR, subtype="PCM_16")
            return tts.Synth(out_path, [])

    monkeypatch.setattr(narration, "get_provider", lambda cfg: FakeVoice({}))
    monkeypatch.setattr(narration, "ROOT", tmp_path)
    import shutil
    monkeypatch.setattr(narration, "_to_wav", lambda src, dst: shutil.copyfile(src, dst))   # no ffmpeg in CI test
    sb = {"scenes": [{"id": "c", "type": "object_counting", "narration": "എണ്ണാം. ഒന്ന്, രണ്ട്, മൂന്ന്.",
                      "sync": ["ഒന്ന്", "രണ്ട്", "മൂന്ന്"]}]}
    tl = narration.build_narration(sb, tmp_path / "out", log=lambda *a: None)
    starts = [w["start"] for w in tl[0]["words"]]
    assert tl[0]["beats"] == [round(s, 4) for s in starts[1:4]]
    assert tl[0]["beats"] == sorted(tl[0]["beats"]) and len(set(tl[0]["beats"])) == 3


def test_beats_fallback_even_spacing():
    beats = resolve_beats({"sync": ["a", "b"]}, [], 1.0, 3.0)
    assert beats == [1.0, 2.0]


# ---- queue -------------------------------------------------------------
def qdata():
    return copy.deepcopy(load_json(ROOT / "publishing_queue.json"))


def test_queue_has_100_unique_topics_all_categories():
    data = qdata()
    assert len(data["queue"]) == 100
    assert q.check_integrity(data) == []
    cats = {i["category"] for i in data["queue"]}
    assert len(cats) == 13


def test_lifecycle_and_invalid_transitions(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "RECEIPT_DIR", tmp_path)
    data = qdata()
    qid = data["queue"][5]["id"]
    for i in data["queue"]:
        i["status"] = "pending"
        i.pop("history", None)          # the live queue may carry history from real runs
    assert q.transition(data, qid, "processing")
    with pytest.raises(RuntimeError):
        q.transition(data, qid, "published", None)        # cannot skip rendered
    assert q.transition(data, qid, "rendered")
    with pytest.raises(RuntimeError):
        q.transition(data, qid, "published", {"queue_id": qid, "status": "processing", "video_id": "1"})
    assert q.transition(data, qid, "published", {"queue_id": qid, "status": "published", "video_id": "123"})
    with pytest.raises(RuntimeError):
        q.transition(data, qid, "pending")                # published is terminal
    assert data["queue"][5]["facebook_video_id"] == "123"
    assert [h["to"] for h in data["queue"][5]["history"]] == ["processing", "rendered", "published"]


def test_retry_blocked_when_receipt_exists(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "RECEIPT_DIR", tmp_path)
    data = qdata()
    item = data["queue"][0]
    item["status"] = "failed"
    (tmp_path / f"{item['id']}.json").write_text(json.dumps({"queue_id": item["id"], "status": "uploaded"}))
    with pytest.raises(RuntimeError, match="receipt"):
        q.transition(data, item["id"], "pending")


def test_duplicate_topic_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "RECEIPT_DIR", tmp_path)
    data = qdata()
    a, b = data["queue"][0], data["queue"][1]
    b["dedupe_key"] = a["dedupe_key"]
    a["status"] = "published"
    a["facebook_video_id"] = "x"
    b["status"] = "pending"
    with pytest.raises(RuntimeError, match="duplicates"):
        q.transition(data, b["id"], "processing")


def test_recover_local_marks_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "RECEIPT_DIR", tmp_path)
    monkeypatch.setenv("GITHUB_RUN_ID", "local")   # CI sets a real run id; this entry belongs to "local"
    qfile = tmp_path / "queue.json"
    data = qdata()
    data["queue"][0].update(status="processing", github_run_id="local")
    qfile.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(q, "QUEUE_FILE", qfile)
    monkeypatch.setattr(q, "load_queue", lambda path=qfile: load_json(qfile))
    monkeypatch.setattr(q, "ROOT", tmp_path)
    assert q.recover(data["queue"][0]["id"], push=False) == "failed"


def _local_queue(tmp_path, monkeypatch, status):
    monkeypatch.setattr(q, "RECEIPT_DIR", tmp_path / "receipts")
    qfile = tmp_path / "queue.json"
    data = qdata()
    data["queue"][0].update(status=status, github_run_id="local")
    qfile.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(q, "QUEUE_FILE", qfile)
    monkeypatch.setattr(q, "load_queue", lambda path=qfile: load_json(qfile))
    monkeypatch.setenv("GITHUB_RUN_ID", "local")
    return qfile, data["queue"][0]["id"]


def test_make_confirmation_publishes_once(tmp_path, monkeypatch):
    qfile, qid = _local_queue(tmp_path, monkeypatch, "verification_pending")
    assert q.confirm_external(qid, "published", "1234567890", push=False) == "published"
    item = next(i for i in load_json(qfile)["queue"] if i["id"] == qid)
    assert item["facebook_video_id"] == "1234567890"
    assert load_json(q.receipt_path(qid))["source"] == "make"
    with pytest.raises(RuntimeError, match="already has a published receipt"):
        q.confirm_external(qid, "published", "999", push=False)


def test_make_failure_blocks_blind_retry(tmp_path, monkeypatch):
    qfile, qid = _local_queue(tmp_path, monkeypatch, "verification_pending")
    q.confirm_external(qid, "failed", push=False)
    data = load_json(qfile)
    with pytest.raises(RuntimeError, match="receipt"):      # failed receipt exists -> no automatic re-queue
        q.transition(data, qid, "pending")


def test_recover_keeps_handed_over_item(tmp_path, monkeypatch):
    qfile, qid = _local_queue(tmp_path, monkeypatch, "verification_pending")
    monkeypatch.setattr(q, "ROOT", tmp_path)
    assert q.recover(qid, push=False) == "verification_pending"


def test_publish_gated_and_uses_kids_secrets(tmp_path, monkeypatch):
    from kids import publish as pub
    cfg = load_json(ROOT / "config" / "kids_config.json")
    assert cfg["facebook"]["token_secret"].startswith("KIDS_")
    assert cfg["facebook"]["page_id_secret"].startswith("KIDS_")
    # without the repository switch, publishing must refuse before any network call
    (tmp_path / "final.mp4").write_bytes(b"x")
    (tmp_path / "report.json").write_text(json.dumps({"passed": True}))
    (tmp_path / "storyboard.json").write_text(json.dumps(load_json(ROOT / "storyboards" / "KID001_alphabet_amma.json")), encoding="utf-8")
    monkeypatch.delenv("KIDS_PUBLISH_ENABLED", raising=False)
    with pytest.raises(RuntimeError, match="disabled"):
        pub.publish(tmp_path, push=False)
