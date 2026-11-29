"""Append-only audit log (M5). One JSON line per event, per case, outside the immutable twin packages.

Each entry carries the SHA-256 of the previous entry, so editing or deleting a past line breaks the chain and
verify() reports it. There are no accounts yet: the actor is whatever the client sends in X-CBYC-User
(default "unknown"). Real authentication is a later milestone.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

_lock = threading.Lock()
_SAFE = re.compile(r"^[A-Za-z0-9_-]+$")
GENESIS = "0" * 64


def _path(root: Path, case_id: str) -> Path:
    if not _SAFE.match(case_id):
        raise ValueError("bad case id")
    return root / "audit" / f"{case_id}.jsonl"


def _entry_hash(entry: dict) -> str:
    return hashlib.sha256(json.dumps(entry, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read(root: Path, case_id: str) -> list[dict]:
    p = _path(root, case_id)
    if not p.is_file():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def append(root: Path, case_id: str, actor: str, action: str, twin_version: int | None, details: dict) -> dict:
    p = _path(root, case_id)
    with _lock:
        p.parent.mkdir(parents=True, exist_ok=True)
        entries = read(root, case_id)
        prev = entries[-1]["hash"] if entries else GENESIS
        entry = {
            "seq": len(entries) + 1,
            "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "actor": (actor or "unknown")[:120],
            "action": action,
            "case_id": case_id,
            "twin_version": twin_version,
            "details": details,
            "prev_hash": prev,
        }
        entry["hash"] = _entry_hash(entry)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry


def verify(entries: list[dict]) -> tuple[bool, str]:
    prev = GENESIS
    for i, e in enumerate(entries, start=1):
        body = {k: v for k, v in e.items() if k != "hash"}
        if e.get("seq") != i:
            return False, f"entry {i}: sequence number is {e.get('seq')}"
        if e.get("prev_hash") != prev:
            return False, f"entry {i}: previous-hash link broken"
        if _entry_hash(body) != e.get("hash"):
            return False, f"entry {i}: content does not match its hash"
        prev = e["hash"]
    return True, f"{len(entries)} entries, chain intact"
