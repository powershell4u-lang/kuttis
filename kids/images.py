"""Pluggable image providers with an on-disk cache and an offline fallback.

Storyboards declare assets, for example:
  {"id": "rabbit", "kind": "character", "prompt": "...", "procedural": "rabbit",
   "variants": ["happy", "sleepy"]}

`prompt` goes to the configured provider. `procedural` names the built-in
illustration used when the provider is unavailable or is "procedural".
Output files: <cache_dir>/<provider>/<asset>[_<variant>]-<hash>.png
"""
from __future__ import annotations

import hashlib
import io
import shutil
import urllib.parse
from abc import ABC, abstractmethod
from pathlib import Path

from PIL import Image

from . import art
from .config import ROOT, load_config


SHARED_ASSETS = ["bg_meadow_sky", "bg_hills_far", "bg_hills_near", "bg_forest_far", "bg_forest_near",
                 "bg_pastel", "sun", "cloud", "star_badge", "heart"]


class ImageProvider(ABC):
    name = "base"

    @abstractmethod
    def generate(self, spec: dict, variant: str | None) -> Image.Image:
        """Return an RGBA image for the asset spec. Raise on failure."""


class ProceduralProvider(ImageProvider):
    name = "procedural"

    def generate(self, spec, variant):
        return art.render(spec.get("procedural") or spec["id"], variant)


class PollinationsProvider(ImageProvider):
    """Free text-to-image over HTTP. Output is opaque, so use it for backgrounds
    and cards. Characters should stay procedural/local to remain consistent."""
    name = "pollinations"

    def generate(self, spec, variant):
        import requests
        cfg = load_config()["images"]["providers"]["pollinations"]
        prompt = spec["prompt"] + (f", {variant}" if variant else "") + ", " + cfg["style_suffix"]
        url = cfg["endpoint"].format(prompt=urllib.parse.quote(prompt))
        seed = int(hashlib.sha256(spec["id"].encode()).hexdigest()[:6], 16)
        r = requests.get(url, params={"width": 1024, "height": 1024, "seed": seed, "nologo": "true"}, timeout=90)
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGBA")


class LocalDirProvider(ImageProvider):
    """Reusable local assets: assets/library/<id>[_<variant>].png"""
    name = "local"

    def generate(self, spec, variant):
        stem = spec["id"] + (f"_{variant}" if variant else "")
        path = ROOT / "assets" / "library" / f"{stem}.png"
        if not path.is_file():
            raise FileNotFoundError(path)
        return Image.open(path).convert("RGBA")


PROVIDERS: dict[str, type[ImageProvider]] = {
    "procedural": ProceduralProvider,
    "pollinations": PollinationsProvider,
    "local": LocalDirProvider,
}


def get_provider(name: str) -> ImageProvider:
    if name not in PROVIDERS:
        raise ValueError(f"Unknown image provider '{name}'. Available: {sorted(PROVIDERS)}")
    return PROVIDERS[name]()


def _cache_path(provider: str, spec: dict, variant: str | None) -> Path:
    key = hashlib.sha256(
        f"{provider}|{spec['id']}|{variant}|{spec.get('prompt', '')}|{spec.get('procedural', '')}".encode()
    ).hexdigest()[:10]
    stem = spec["id"] + (f"_{variant}" if variant else "")
    d = ROOT / load_config()["images"]["cache_dir"] / provider
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{stem}-{key}.png"


def ensure_asset(spec: dict, variant: str | None = None, log=print) -> Path:
    cfg = load_config()["images"]
    primary, fallback = cfg["provider"], cfg["fallback"]
    cached = _cache_path(primary, spec, variant)
    if cached.is_file():
        return cached
    try:
        img = get_provider(primary).generate(spec, variant)
        used = primary
    except Exception as exc:  # provider down, rate limited, missing asset...
        log(f"  image provider '{primary}' failed for {spec['id']} ({exc}); using '{fallback}'")
        cached = _cache_path(fallback, spec, variant)
        if cached.is_file():
            return cached
        img = get_provider(fallback).generate(spec, variant)
        used = fallback
    path = _cache_path(used, spec, variant)
    img.save(path)
    return path


def build_assets(storyboard: dict, out_dir: Path, log=print) -> dict:
    """Generate every asset a storyboard declares; returns {key: relative path}.

    Keys are 'id' or 'id:variant'. Files are copied into out_dir/assets so a
    build folder is self-contained and uploadable as an artifact.
    """
    manifest = {}
    adir = Path(out_dir) / "assets"
    adir.mkdir(parents=True, exist_ok=True)
    declared = {a["id"] for a in storyboard.get("assets", [])}
    # shared scenery and branding art is always procedural (no prompt needed, never text)
    shared = [{"id": k, "kind": "prop", "prompt": k, "procedural": k} for k in SHARED_ASSETS if k not in declared]
    for spec in storyboard.get("assets", []) + shared:
        if spec in shared:
            cached = _cache_path("procedural", spec, None)
            if not cached.is_file():
                get_provider("procedural").generate(spec, None).save(cached)
            dst = adir / f"{spec['id']}.png"
            shutil.copyfile(cached, dst)
            manifest[spec["id"]] = f"assets/{spec['id']}.png"
            continue
        variants = [None] + list(spec.get("variants", []))
        for v in variants:
            src = ensure_asset(spec, v, log)
            key = spec["id"] if v is None else f"{spec['id']}:{v}"
            dst = adir / (f"{spec['id']}" + (f"_{v}" if v else "") + ".png")
            shutil.copyfile(src, dst)
            manifest[key] = str(dst.relative_to(out_dir)).replace("\\", "/")
            log(f"  asset {key:<22} -> {manifest[key]}")
    return manifest
