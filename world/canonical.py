"""Canonical serialization and hashing (Plan 49 §10.2).

Rules (fixed before any run):
- JSON: sort_keys, separators (",", ":"), ensure_ascii=False, UTF-8.
- floats: Python repr (shortest round-trip). NaN/Inf are illegal -> ValueError.
- -0.0 in JSON payloads is normalised to 0.0 (declared rule); array hashes are
  bitwise over little-endian float64 bytes (sign of zero included).
- No wall time, hostname, PID or random UUID may enter a scientific record.
"""
from __future__ import annotations

import hashlib
import json
import math
from fractions import Fraction
from typing import Any

import numpy as np


def _norm(obj: Any) -> Any:
    if isinstance(obj, bool) or obj is None or isinstance(obj, str):
        return obj
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        f = float(obj)
        if math.isnan(f) or math.isinf(f):
            raise ValueError("NaN/Inf are illegal in canonical records")
        if f == 0.0:
            return 0.0
        return f
    if isinstance(obj, Fraction):
        return {"num": obj.numerator, "den": obj.denominator}
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if not isinstance(k, str):
                raise TypeError("canonical dict keys must be str")
            out[k] = _norm(v)
        return out
    if isinstance(obj, (list, tuple)):
        return [_norm(v) for v in obj]
    raise TypeError(f"type not canonicalisable: {type(obj).__name__}")


def canonical_json(obj: Any) -> str:
    return json.dumps(_norm(obj), sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_json(obj: Any) -> str:
    return sha256_bytes(canonical_json(obj).encode("utf-8"))


def array_bytes(a: np.ndarray) -> bytes:
    a = np.ascontiguousarray(a)
    if a.dtype.kind == "f":
        a = a.astype("<f8", copy=False)
    elif a.dtype.kind in "iu":
        a = a.astype("<i8", copy=False)
    return a.tobytes(order="C")


def chain(prev_hex: str, record: Any) -> str:
    """Hash chain: h_k = sha256(h_{k-1} || canonical(record))."""
    h = hashlib.sha256()
    h.update(bytes.fromhex(prev_hex))
    h.update(canonical_json(record).encode("utf-8"))
    return h.hexdigest()


GENESIS = "0" * 64


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()
