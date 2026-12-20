"""Canonical scientific-state encoding and non-pickle checkpoints.

Canonical JSON uses UTF-8, sorted string keys, compact separators and no
NaN/Infinity. Float signed zero is preserved in JSON and raw array bytes; no
rounding, key filtering, or precision reduction occurs. Arrays are explicitly
tagged with little-endian dtype, byte order, C order, shape and base64 bytes.
Only float64/int64/uint64 arrays are permitted. Dictionary keys of the form
``__name__`` are reserved for codec tags and cannot be supplied as plain data.

The caller supplies scientific state to state_hash; this module never decides
which fields to exclude. External checkpoint/state-hash metadata belongs to
the journal owner.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import math
import os
import tempfile
from pathlib import Path

import numpy as np

ARRAY_TAG = "__ndarray__"
ARRAY_KEYS = {ARRAY_TAG, "dtype", "shape", "byteorder", "order"}
DTYPES = {"f": "<f8", "i": "<i8", "u": "<u8"}


def _reserved(key):
    return key.startswith("__") and key.endswith("__")


def _string(value):
    # Reject lone surrogates rather than emitting non-UTF8 scientific data.
    value.encode("utf-8", errors="strict")
    return value


def _pack(value):
    if isinstance(value, np.ndarray):
        if value.dtype.kind not in DTYPES or value.dtype.itemsize != 8 or value.dtype.fields is not None:
            raise TypeError("only float64/int64/uint64 ndarrays are supported")
        if value.dtype.kind == "f" and not np.isfinite(value).all():
            raise ValueError("nonfinite ndarray values are forbidden")
        dtype = DTYPES[value.dtype.kind]
        little_endian = value.astype(np.dtype(dtype), copy=False)
        return {ARRAY_TAG: base64.b64encode(little_endian.tobytes(order="C")).decode("ascii"),
                "dtype": dtype, "shape": list(value.shape), "byteorder": "little", "order": "C"}
    if isinstance(value, np.generic):
        # .item() is exact for <=64-bit numeric scalars. A longdouble conversion
        # could silently round; reject it rather than claim exact encoding.
        if value.dtype.kind == "f" and value.dtype.itemsize > 8:
            raise TypeError("NumPy floating scalars wider than float64 are unsupported")
        converted = value.item()
        if isinstance(converted, np.generic):
            raise TypeError(f"unsupported NumPy scalar dtype {value.dtype}")
        return _pack(converted)
    if value is None or type(value) in (bool, int):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("NaN/Infinity are forbidden")
        return value
    if type(value) is str:
        return _string(value)
    if type(value) is list:
        return [_pack(item) for item in value]
    if type(value) is dict:
        result = {}
        for key, item in value.items():
            if type(key) is not str:
                raise TypeError("canonical dictionaries require string keys")
            _string(key)
            if _reserved(key):
                raise ValueError(f"reserved or unknown codec tag {key!r}")
            result[key] = _pack(item)
        return result
    raise TypeError(f"unsupported scientific-state type: {type(value).__name__}")


def dumps(value) -> bytes:
    """Encode complete state, preserving every key, float bit value and array."""
    return json.dumps(_pack(value), ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"nonfinite JSON constant {value!r}")


def _unpack(value):
    if type(value) is dict:
        if ARRAY_TAG in value:
            if set(value) != ARRAY_KEYS:
                raise ValueError("ndarray tag has missing or unknown metadata")
            dtype = value["dtype"]
            if not isinstance(dtype, str) or dtype not in DTYPES.values():
                raise ValueError("unknown/unsupported ndarray dtype tag")
            if value["byteorder"] != "little" or value["order"] != "C":
                raise ValueError("ndarray tag must explicitly use little-endian C order")
            shape = value["shape"]
            if type(shape) is not list or any(type(n) is not int or n < 0 for n in shape):
                raise ValueError("ndarray shape must contain nonnegative integer dimensions")
            payload = value[ARRAY_TAG]
            if type(payload) is not str:
                raise ValueError("ndarray base64 payload must be a string")
            try:
                raw = base64.b64decode(payload.encode("ascii"), validate=True)
            except (ValueError, UnicodeEncodeError, binascii.Error) as error:
                raise ValueError("invalid ndarray base64 payload") from error
            required = math.prod(shape) * 8
            if len(raw) != required:
                raise ValueError("ndarray payload length does not match its dtype/shape")
            try:
                # Own the decoded memory so a restore can safely mutate state.
                array = np.frombuffer(raw, dtype=np.dtype(dtype)).reshape(shape, order="C").copy(order="C")
            except (ValueError, OverflowError) as error:
                raise ValueError("invalid ndarray dimensions") from error
            if array.dtype.kind == "f" and not np.isfinite(array).all():
                raise ValueError("nonfinite ndarray payload is forbidden")
            return array
        for key in value:
            _string(key)
            if _reserved(key):
                raise ValueError(f"unknown codec tag {key!r}")
        return {key: _unpack(item) for key, item in value.items()}
    if type(value) is list:
        return [_unpack(item) for item in value]
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("nonfinite decoded number is forbidden")
    elif type(value) is str:
        _string(value)
    elif value is not None and type(value) not in (bool, int):
        raise TypeError(f"unsupported decoded type {type(value).__name__}")
    return value


def loads(data: bytes):
    """Decode safely without pickle, duplicate-key overwrite, or unknown tags."""
    if type(data) is not bytes:
        raise TypeError("loads expects UTF-8 bytes")
    parsed = json.loads(data.decode("utf-8", errors="strict"),
                        object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    return _unpack(parsed)


def state_hash(state) -> str:
    """SHA256 over the entire canonical state; no omission or rounding."""
    return hashlib.sha256(dumps(state)).hexdigest()


def atomic_write(path, data: bytes):
    """Durably replace a projection using a same-directory temporary file.

    Atomic replacement does not itself make multiple files one transaction.
    The journal owner must publish references only after this succeeds.
    """
    if type(data) is not bytes:
        raise TypeError("atomic_write expects bytes")
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=destination.name + ".tmp-", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, destination)
        directory_fd = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.lexists(temporary):
            os.unlink(temporary)


def checkpoint_npz(path, state):
    """Write canonical state as a uint8 NPZ payload; preserve existing evidence.

    The simulation has one writer. Existing paths (including symlinks) are
    rejected. The journal owner records the complete state hash/metadata and
    publishes the checkpoint reference after durable file creation.
    """
    destination = Path(path)
    if os.path.lexists(destination):
        raise FileExistsError(f"checkpoint already exists: {destination}")
    payload = np.frombuffer(dumps(state), dtype=np.uint8)
    buffer = io.BytesIO()
    np.savez(buffer, payload=payload)
    atomic_write(destination, buffer.getvalue())


def load_checkpoint_npz(path):
    """Read the one uint8 payload using allow_pickle=False, then safe loads."""
    with np.load(Path(path), allow_pickle=False) as checkpoint:
        if checkpoint.files != ["payload"]:
            raise ValueError("checkpoint must contain exactly one payload array")
        payload = checkpoint["payload"]
        if payload.dtype != np.dtype(np.uint8) or payload.ndim != 1:
            raise ValueError("checkpoint payload must be a 1D uint8 array")
        return loads(payload.tobytes(order="C"))
