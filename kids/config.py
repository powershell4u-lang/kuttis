"""Project paths and configuration loading."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config" / "kids_config.json"
CATALOG_FILE = ROOT / "catalog" / "animation_catalog.json"
TEMPLATES_FILE = ROOT / "templates" / "video_templates.json"
QUEUE_FILE = ROOT / "publishing_queue.json"
RECEIPT_DIR = ROOT / "publishing_receipts"
BUILD_DIR = ROOT / "build"


@lru_cache(maxsize=1)
def load_config() -> dict:
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    """Atomic JSON write (temp file + replace)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)
