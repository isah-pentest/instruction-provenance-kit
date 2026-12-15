"""Canonical JSON, SHA-256 helpers and an append-only hash-chained JSONL log.

Canonical form (V3.1 section 7): UTF-8, sorted keys, compact separators, no NaN.
A chained entry carries prev_hash and entry_hash; entry_hash is the SHA-256 of the
canonical entry without its own entry_hash field.
"""
import hashlib
import json
import os

GENESIS = "0" * 64


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class ChainLog:
    """Append-only JSONL log in which every entry commits to the previous one."""

    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self._prev = GENESIS
        self._seq = 0
        if os.path.exists(path):
            entries = read_chain(path)
            verify_chain(entries)
            if entries:
                self._prev = entries[-1]["entry_hash"]
                self._seq = entries[-1]["seq"] + 1

    def append(self, record: dict) -> dict:
        entry = dict(record)
        entry["seq"] = self._seq
        entry["prev_hash"] = self._prev
        entry["entry_hash"] = sha256_bytes(canonical(entry))
        with open(self.path, "ab") as f:
            f.write(canonical(entry) + b"\n")
            f.flush()
            os.fsync(f.fileno())
        self._prev = entry["entry_hash"]
        self._seq += 1
        return entry

    @property
    def head(self) -> str:
        return self._prev


def read_chain(path: str) -> list:
    with open(path, "rb") as f:
        return [json.loads(line) for line in f if line.strip()]


def verify_chain(entries: list) -> str:
    """Raise ValueError on any break; return the head hash."""
    prev = GENESIS
    for i, e in enumerate(entries):
        if e.get("seq") != i:
            raise ValueError(f"sequence break at index {i}")
        if e.get("prev_hash") != prev:
            raise ValueError(f"prev_hash mismatch at seq {i}")
        body = {k: v for k, v in e.items() if k != "entry_hash"}
        if sha256_bytes(canonical(body)) != e.get("entry_hash"):
            raise ValueError(f"entry_hash mismatch at seq {i}")
        prev = e["entry_hash"]
    return prev
