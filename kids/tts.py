"""Pluggable Malayalam TTS providers.

Each provider turns text into an audio file (mp3 or wav) and may return word
timings. Selection: config["tts"]["provider"], overridable with KIDS_TTS_PROVIDER.

Verified: edge  -> ml-IN-SobhanaNeural (female) and ml-IN-MidhunNeural (male) exist,
                    word boundaries are returned for Malayalam.
Unverified (needs your API key): elevenlabs, google.
"""
from __future__ import annotations

import asyncio
import base64
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Synth:
    path: Path
    words: list = field(default_factory=list)  # [{"text", "start", "end"}] seconds from audio start


class TTSProvider(ABC):
    name = "base"
    extension = "mp3"
    word_timing = True      # provider returns word boundaries

    def __init__(self, cfg: dict):
        self.cfg = cfg

    def fingerprint(self, speed: float) -> str:
        """String folded into the cache key (voice/model/speed)."""
        return f"{self.name}|{speed}|" + "|".join(f"{k}={v}" for k, v in sorted(self.cfg.items()) if k != "cost")

    @abstractmethod
    def synthesize(self, text: str, out_path: Path, speed: float) -> Synth: ...


class EdgeTTS(TTSProvider):
    name = "edge"

    def synthesize(self, text, out_path, speed):
        import edge_tts
        rate = f"{round((speed - 1) * 100):+d}%"
        words: list = []

        async def run():
            comm = edge_tts.Communicate(text, self.cfg["voice"], rate=rate, pitch=self.cfg.get("pitch", "+0Hz"),
                                        boundary="WordBoundary")
            with open(out_path, "wb") as fh:
                async for chunk in comm.stream():
                    if chunk["type"] == "audio":
                        fh.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        s = chunk["offset"] / 1e7
                        words.append({"text": chunk["text"], "start": s, "end": s + chunk["duration"] / 1e7})

        for attempt in range(3):
            try:
                words.clear()
                asyncio.run(run())
                break
            except Exception:
                if attempt == 2:
                    raise
        return Synth(Path(out_path), words)


class ElevenLabsTTS(TTSProvider):
    name = "elevenlabs"

    def synthesize(self, text, out_path, speed):
        import requests
        key = os.environ.get(self.cfg["api_key_env"])
        voice = os.environ.get(self.cfg["voice_id_env"])
        if not key or not voice:
            raise RuntimeError(f"Set {self.cfg['api_key_env']} and {self.cfg['voice_id_env']}.")
        r = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps",
            headers={"xi-api-key": key},
            json={"text": text, "model_id": self.cfg["model_id"],
                  "voice_settings": {"stability": 0.5, "similarity_boost": 0.8, "speed": max(0.7, min(1.2, speed))}},
            timeout=120)
        r.raise_for_status()
        data = r.json()
        Path(out_path).write_bytes(base64.b64decode(data["audio_base64"]))
        return Synth(Path(out_path), _words_from_chars(data.get("alignment")))


class GoogleTTS(TTSProvider):
    name = "google"

    def synthesize(self, text, out_path, speed):
        import requests
        key = os.environ.get(self.cfg["api_key_env"])
        if not key:
            raise RuntimeError(f"Set {self.cfg['api_key_env']}.")
        r = requests.post(
            "https://texttospeech.googleapis.com/v1/text:synthesize", params={"key": key},
            json={"input": {"text": text},
                  "voice": {"languageCode": self.cfg["language_code"], "name": self.cfg["voice"]},
                  "audioConfig": {"audioEncoding": "MP3", "speakingRate": speed}},
            timeout=120)
        r.raise_for_status()
        Path(out_path).write_bytes(base64.b64decode(r.json()["audioContent"]))
        return Synth(Path(out_path), [])


def _words_from_chars(al):
    """ElevenLabs character alignment -> word list."""
    if not al:
        return []
    chars, starts, ends = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    words, cur, s = [], "", None
    for ch, a, b in zip(chars, starts, ends):
        if ch.isspace():
            if cur:
                words.append({"text": cur, "start": s, "end": e})
                cur, s = "", None
            continue
        if s is None:
            s = a
        cur += ch
        e = b
    if cur:
        words.append({"text": cur, "start": s, "end": e})
    return words


class SarvamTTS(TTSProvider):
    """Sarvam AI Bulbul (Indian-language TTS, ml-IN). Paid after free signup credit.
    No word timings: narration.py synthesizes counting scenes phrase by phrase instead."""
    name = "sarvam"
    extension = "wav"
    word_timing = False

    def synthesize(self, text, out_path, speed):
        import requests
        key = os.environ.get(self.cfg["api_key_env"])
        if not key:
            raise RuntimeError(f"Set {self.cfg['api_key_env']}.")
        speaker = os.environ.get("KIDS_SARVAM_SPEAKER") or self.cfg["speaker"]
        body = {"text": text, "language_code": "ml-IN", "speaker": speaker, "model": self.cfg["model"],
                "pace": max(0.5, min(2.0, speed)), "speech_sample_rate": 24000}
        if self.cfg.get("pitch") is not None:
            body["pitch"] = self.cfg["pitch"]
        for attempt in range(3):
            r = requests.post("https://api.sarvam.ai/text-to-speech", headers={"api-subscription-key": key},
                              json=body, timeout=120)
            if r.status_code in (429, 500, 502, 503) and attempt < 2:
                import time
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"Sarvam HTTP {r.status_code}: {r.text[:300]}")
            break
        Path(out_path).write_bytes(base64.b64decode(r.json()["audios"][0]))
        return Synth(Path(out_path), [])

    def fingerprint(self, speed: float) -> str:
        speaker = os.environ.get("KIDS_SARVAM_SPEAKER") or self.cfg["speaker"]
        return f"sarvam|{self.cfg['model']}|{speaker}|{speed}|{self.cfg.get('pitch')}"


PROVIDERS = {"edge": EdgeTTS, "elevenlabs": ElevenLabsTTS, "google": GoogleTTS, "sarvam": SarvamTTS}


def get_provider(config: dict) -> TTSProvider:
    name = os.environ.get("KIDS_TTS_PROVIDER") or config["tts"]["provider"]
    if name not in PROVIDERS:
        raise ValueError(f"Unknown TTS provider '{name}'. Available: {sorted(PROVIDERS)}")
    return PROVIDERS[name](config["tts"]["providers"][name])
