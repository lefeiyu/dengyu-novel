"""可落盘的流水线检查点与已出图片缓存（重试续跑复用，避免重复扣费）。"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

CKPT_VERSION = 1
INTERNAL_OPTION_PREFIXES = ("_resume", "_retry")


def _safe_part(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z_-]", "", str(value or ""))[:64]


def source_fingerprint(raw: str, scope: str) -> str:
    text = str(raw or "")
    probe = text[:60000] + text[-20000:] + str(len(text)) + "|" + str(scope)
    return hashlib.sha256(probe.encode("utf-8")).hexdigest()


def options_fingerprint(options: dict | None) -> str:
    clean = {k: v for k, v in (options or {}).items() if not str(k).startswith(INTERNAL_OPTION_PREFIXES)}
    raw = json.dumps(clean, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def prompt_hash(*parts: Any) -> str:
    raw = "||".join(str(p or "") for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def asset_file_exists(base_dir: Path, url: str) -> bool:
    """确认缓存的图片文件确实还在本地磁盘（防止文件被清理后复用坏链）。"""
    u = str(url or "").strip()
    if not u or u.startswith("http://") or u.startswith("https://"):
        return False
    rel = u.lstrip("/")
    if not rel.startswith("uploads/"):
        return False
    candidates = [
        Path(base_dir) / rel,
        Path(__file__).resolve().parent / rel,
        Path(os.environ.get("STORYFORGE_DATA", str(Path(__file__).resolve().parent))) / rel,
    ]
    for p in candidates:
        try:
            if p.is_file() and p.stat().st_size > 0:
                return True
        except OSError:
            continue
    return False


class CheckpointStore:
    def __init__(self, base_dir: Path, work_id: int, chain_id: str):
        self.base_dir = Path(base_dir)
        self.work_id = int(work_id)
        self.chain_id = str(chain_id)
        self.path = self.base_dir / "pipeline_checkpoints" / f"work_{int(work_id)}_chain_{_safe_part(self.chain_id)}.json"

    def load_valid(self, source_hash: str, options_hash: str) -> dict:
        try:
            if not self.path.is_file():
                return {}
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("version") != CKPT_VERSION:
                return {}
            if int(data.get("work_id") or -1) != self.work_id:
                return {}
            if data.get("source_hash") != source_hash or data.get("options_hash") != options_hash:
                return {}
            return data
        except Exception:
            return {}

    def fresh(self, source_hash: str, options_hash: str, options: dict | None = None) -> dict:
        return {
            "version": CKPT_VERSION, "work_id": self.work_id, "chain_id": self.chain_id,
            "source_hash": source_hash, "options_hash": options_hash,
            "options": {k: v for k, v in (options or {}).items() if not str(k).startswith(INTERNAL_OPTION_PREFIXES)},
            "stages": {}, "chapters": {}, "images": {}, "extract_cache": {},
        }

    def save(self, data: dict) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(f".tmp_{os.getpid()}")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
            return True
        except OSError:
            return False


def delete_work_checkpoints(base_dir: Path, work_id: int) -> int:
    folder = Path(base_dir) / "pipeline_checkpoints"
    removed = 0
    if folder.is_dir():
        for p in folder.glob(f"work_{int(work_id)}_chain_*.json"):
            try:
                p.unlink(missing_ok=True)
                removed += 1
            except OSError:
                pass
    canon_dir = Path(base_dir) / "narrative_canon"
    if canon_dir.is_dir():
        for p in canon_dir.glob(f"work{int(work_id)}_*.json"):
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass
    return removed