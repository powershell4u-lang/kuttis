"""Per-scene narration, exact durations and the audio-driven timeline.

Outputs (in the build dir):
  audio/scene_001.wav ...   lead-in silence + speech + pause, mono 24 kHz PCM
  narration.wav             all scenes concatenated
  timeline.json             per-scene start / speech_start / speech_end / end, word times, beats
Durations are measured from the actual samples, never estimated.
"""
from __future__ import annotations

import hashlib
import subprocess
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

from .config import ROOT, load_config, write_json
from .tts import get_provider

SR = 24000
PHRASE_GAP = 0.18           # seconds between phrases when a voice has no word timings
SILENCE_THRESHOLD = 0.006   # amplitude below which edges are trimmed
KEEP_EDGE = 0.04            # seconds of natural silence kept after trimming


def _to_wav(src: Path, dst: Path):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", str(SR),
                    "-sample_fmt", "s16", str(dst)], check=True)


def _trim(x: np.ndarray):
    """Trim silent edges. Returns (samples, seconds trimmed at the start)."""
    idx = np.where(np.abs(x) > SILENCE_THRESHOLD)[0]
    if idx.size == 0:
        return x, 0.0
    keep = int(KEEP_EDGE * SR)
    a, b = max(0, idx[0] - keep), min(len(x), idx[-1] + keep)
    return x[a:b], a / SR


PRONUNCIATION_FILE = ROOT / "config" / "pronunciation.json"


def _lexicon() -> dict:
    if not PRONUNCIATION_FILE.is_file():
        return {}
    import json
    words = json.loads(PRONUNCIATION_FILE.read_text(encoding="utf-8")).get("words", {})
    return {unicodedata.normalize("NFC", k): unicodedata.normalize("NFC", v) for k, v in words.items()}


def _is_letter(ch: str) -> bool:
    return ch.isalnum() or unicodedata.category(ch).startswith("M") or ch in "\u200c\u200d"


def apply_lexicon(text: str, lexicon: dict | None = None) -> str:
    """Replace whole words with their spoken form (longest first). A match must not be glued to
    other letters, so 'നാല്' is replaced but 'നാല്പത്' is not."""
    lex = _lexicon() if lexicon is None else lexicon
    if not lex:
        return text
    out, i = [], 0
    keys = sorted(lex, key=len, reverse=True)
    while i < len(text):
        for k in keys:
            if text.startswith(k, i) and (i == 0 or not _is_letter(text[i - 1])) and \
                    (i + len(k) == len(text) or not _is_letter(text[i + len(k)])):
                out.append(lex[k])
                i += len(k)
                break
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def speakable(text: str) -> str:
    """Text as sent to TTS: pronunciation overrides applied; '...' / '…' become commas (Edge TTS
    drops the connection on ellipses in Malayalam text); repeated punctuation and spaces collapsed."""
    import re
    t = apply_lexicon(unicodedata.normalize("NFC", text))
    t = re.sub(r"\s*(?:\.{2,}|…)+\s*", ", ", t)
    t = re.sub(r"([!?])\1+", r"\1", t)
    t = re.sub(r",\s*([!?.])", r"\1", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" ,")
    return t


def counting_cadence(text: str, sync: list) -> str:
    """Counting words spoken as separate short sentences ('ഒന്ന്. രണ്ട്. മൂന്ന്.'): the voice then
    says each number fully (chosen by listening: _review/pronunciation/numbers_D). Only the counted
    words are changed; other commas stay."""
    import re
    for token in sync or []:
        t = re.escape(unicodedata.normalize("NFC", token))
        text = re.sub(rf"(?<![\w\u0D00-\u0D7F]){t}\s*,", lambda m: m.group(0).rstrip(" ,") + ".", text)
    return text


def split_phrases(text: str) -> list:
    """'നമുക്ക് എണ്ണാം. ഒന്ന്, രണ്ട്!' -> ['നമുക്ക് എണ്ണാം.', 'ഒന്ന്,', 'രണ്ട്!']"""
    import re
    return [p.strip() for p in re.findall(r"[^,.!?]+[,.!?]*", text) if p.strip(" ,.!?")]


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s)
    return "".join(ch for ch in s if ch.isalnum() or unicodedata.category(ch).startswith("M"))


def resolve_beats(scene: dict, words: list, speech_start: float, speech_end: float) -> list:
    """Absolute times for scene['sync'] tokens (matched against spoken words in order).
    Falls back to even spacing across the speech when timings are unavailable."""
    sync = scene.get("sync") or []
    if not sync:
        return []
    beats, cursor = [], 0
    for token in sync:
        t = _norm(apply_lexicon(token))   # the voice speaks the respelled form
        hit = None
        for i in range(cursor, len(words)):
            if t and t in _norm(words[i]["text"]):
                hit = i
                break
        if hit is None:
            beats = []
            break
        beats.append(words[hit]["start"])
        cursor = hit + 1
    if len(beats) == len(sync):
        return beats
    span = max(0.1, speech_end - speech_start)
    return [speech_start + span * i / len(sync) for i in range(len(sync))]


def build_narration(storyboard: dict, out_dir: Path, log=print) -> list:
    cfg = load_config()
    out_dir = Path(out_dir)
    adir = out_dir / "audio"
    adir.mkdir(parents=True, exist_ok=True)
    cache = ROOT / "assets" / "cache" / "tts"
    cache.mkdir(parents=True, exist_ok=True)

    provider = get_provider(cfg)
    # One house voice: config decides the speed for every video (storyboard "speed" is ignored
    # unless the config has none), so changing the voice is a single edit in kids_config.json.
    speed = float(cfg["tts"].get("speed") or storyboard.get("speed") or 0.9)
    lead = float(cfg["tts"]["lead_in_seconds"])
    default_pause = float(cfg["tts"]["default_pause_seconds"])
    log(f"TTS provider: {provider.name} | speed {speed}")

    def synth(text: str, tag: str):
        """Cached synthesis -> (trimmed mono samples, words relative to trimmed start)."""
        import json
        key = hashlib.sha256((provider.fingerprint(speed) + "|" + text).encode("utf-8")).hexdigest()[:16]
        raw = cache / f"{key}.{provider.extension}"
        words_file = cache / f"{key}.words.json"
        if raw.is_file() and words_file.is_file():
            words = json.loads(words_file.read_text(encoding="utf-8"))
            log(f"  {tag:<24} cached")
        else:
            words = provider.synthesize(text, raw, speed).words
            write_json(words_file, words)
            log(f"  {tag:<24} synthesized")
        tmp = adir / f"_{key}.wav"
        _to_wav(raw, tmp)
        speech, trimmed = _trim(sf.read(tmp, dtype="float32")[0])
        tmp.unlink()
        return speech, [{"text": w["text"], "start": max(0.0, w["start"] - trimmed),
                         "end": max(0.0, w["end"] - trimmed)} for w in words]

    timeline, parts, cursor = [], [], 0.0
    for n, scene in enumerate(storyboard["scenes"], 1):
        text = speakable(counting_cadence(scene["narration"], scene.get("sync")))
        tag = f"scene {n:02d} {scene['id']}"
        if scene.get("sync") and not getattr(provider, "word_timing", True):
            # no word timings from this voice: speak phrase by phrase, so each counted word
            # gets an exact start time (the phrase boundaries become the "words")
            gap = np.zeros(int(PHRASE_GAP * SR), np.float32)
            chunks, words, t = [], [], 0.0
            for i, phrase in enumerate(split_phrases(text)):
                s, _ = synth(phrase, f"{tag}.{i + 1}")
                words.append({"text": phrase, "start": t, "end": t + len(s) / SR})
                chunks += [s, gap]
                t += (len(s) + len(gap)) / SR
            speech = np.concatenate(chunks[:-1]) if chunks else np.zeros(1, np.float32)
        else:
            speech, words = synth(text, tag)
        trimmed = 0.0
        # word times: shift by the trimmed amount, then by lead-in
        words_abs = [{"text": w["text"], "start": cursor + lead + max(0.0, w["start"] - trimmed + KEEP_EDGE * 0),
                      "end": cursor + lead + max(0.0, w["end"] - trimmed)} for w in words]
        pause = float(scene.get("pause_after", default_pause))
        audio = np.concatenate([np.zeros(int(lead * SR), np.float32), speech,
                                np.zeros(int(pause * SR), np.float32)])
        sf.write(adir / f"scene_{n:03d}.wav", audio, SR, subtype="PCM_16")
        dur = len(audio) / SR
        speech_start = cursor + lead
        speech_end = speech_start + len(speech) / SR
        timeline.append({
            "id": scene["id"], "type": scene["type"], "narration": text,
            "start": round(cursor, 4), "speech_start": round(speech_start, 4),
            "speech_end": round(speech_end, 4), "end": round(cursor + dur, 4), "duration": round(dur, 4),
            "words": [{"text": w["text"], "start": round(w["start"], 4), "end": round(w["end"], 4)} for w in words_abs],
            "beats": [round(b, 4) for b in resolve_beats(scene, words_abs, speech_start, speech_end)],
            "audio_file": f"audio/scene_{n:03d}.wav",
        })
        parts.append(audio)
        cursor += dur
        log(f"    {dur:5.2f}s total (speech {len(speech) / SR:4.2f}s)")
    full = np.concatenate(parts)
    sf.write(out_dir / "narration.wav", full, SR, subtype="PCM_16")
    write_json(out_dir / "timeline.json", timeline)
    log(f"Narration total: {len(full) / SR:.2f}s")
    return timeline
