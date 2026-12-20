"""State identity, RNG roundtrip and safe checkpoint tests for board execution."""
import base64
import copy
import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from world2.codec import atomic_write, checkpoint_npz, dumps, load_checkpoint_npz, loads, state_hash


class CodecTests(unittest.TestCase):
    def test_sorted_utf8_compact_primitives_and_numpy_scalars(self):
        payload = {"中文": [np.int64(-3), np.uint64(2**64 - 1), np.float32(1.5), np.bool_(True), None], "a": 2}
        encoded = dumps(payload)
        self.assertTrue(encoded.startswith(b'{"a":2,'))
        self.assertIn("中文".encode("utf-8"), encoded)
        self.assertNotIn(b": ", encoded)
        self.assertEqual(loads(encoded), {"a": 2, "中文": [-3, 2**64 - 1, 1.5, True, None]})
        self.assertEqual(dumps(payload), dumps(dict(reversed(list(payload.items())))))

    def test_arrays_roundtrip_own_memory_and_explicit_c_order_le(self):
        arrays = {"f": np.arange(24, dtype=">f8").reshape(4, 6)[:, ::2],
                  "i": np.array([-2**63, 2**63 - 1], dtype=np.int64),
                  "u": np.array([0, 2**64 - 1], dtype=np.uint64),
                  "scalar": np.array(-0.0, dtype=np.float64),
                  "empty": np.empty((2, 0, 3), dtype=np.float64)}
        encoded = dumps(arrays)
        decoded = loads(encoded)
        for key, original in arrays.items():
            np.testing.assert_array_equal(decoded[key], original)
            self.assertEqual(decoded[key].shape, original.shape)
            self.assertTrue(decoded[key].flags.c_contiguous)
            self.assertTrue(decoded[key].flags.writeable)
        self.assertEqual(json.loads(encoded)["f"]["dtype"], "<f8")
        self.assertEqual(json.loads(encoded)["f"]["byteorder"], "little")
        self.assertEqual(json.loads(encoded)["f"]["order"], "C")
        decoded["f"][0, 0] = 777
        self.assertEqual(arrays["f"][0, 0], 0.0)

    def test_equivalent_endian_and_layout_have_same_canonical_hash(self):
        a = np.arange(12, dtype=np.float64).reshape(3, 4)
        self.assertEqual(state_hash({"a": a}), state_hash({"a": a.astype(">f8")}))
        self.assertEqual(state_hash({"a": a}), state_hash({"a": np.asfortranarray(a)}))

    def test_signed_zero_preserved_and_hashes_differ(self):
        self.assertTrue(math.copysign(1.0, loads(dumps(-0.0))) < 0)
        self.assertNotEqual(state_hash(-0.0), state_hash(0.0))
        neg = np.array([-0.0], dtype=np.float64)
        pos = np.array([0.0], dtype=np.float64)
        self.assertNotEqual(state_hash(neg), state_hash(pos))
        self.assertTrue(np.signbit(loads(dumps(neg)))[0])

    def test_every_key_and_exact_float_difference_affects_hash(self):
        baseline = {"clock": 1, "value": 1.0, "observers": 0}
        self.assertEqual(state_hash(baseline), hashlib.sha256(dumps(baseline)).hexdigest())
        changed = dict(baseline, observers=1)
        self.assertNotEqual(state_hash(baseline), state_hash(changed))
        changed = dict(baseline, value=float(np.nextafter(1.0, 2.0)))
        self.assertNotEqual(state_hash(baseline), state_hash(changed))

    def test_pcg64_and_philox_rng_restore_continue_exactly(self):
        for bit_generator in (np.random.PCG64, np.random.Philox):
            original = np.random.Generator(bit_generator(123))
            original.random(11)
            state = loads(dumps(original.bit_generator.state))
            restored = np.random.Generator(bit_generator(999))
            restored.bit_generator.state = state
            np.testing.assert_array_equal(original.integers(0, 2**63, size=100),
                                          restored.integers(0, 2**63, size=100))

    def test_nonfinite_scalar_and_array_rejected_both_directions(self):
        for value in (float("nan"), float("inf"), -float("inf"), np.float64(float("nan")),
                      np.array([float("inf")], dtype=np.float64)):
            with self.assertRaises(ValueError):
                dumps(value)
        for raw in (b"NaN", b"Infinity", b"-Infinity", b"1e999"):
            with self.assertRaises(ValueError):
                loads(raw)
        tag = json.loads(dumps(np.array([1.0], dtype=np.float64)))
        tag["__ndarray__"] = base64.b64encode(np.array([np.nan], dtype="<f8").tobytes()).decode("ascii")
        with self.assertRaises(ValueError):
            loads(json.dumps(tag).encode())

    def test_unsupported_python_types_keys_and_array_dtypes_rejected(self):
        for value in ({1: "not a string key"}, (1, 2), {1, 2}, complex(1, 2), object(),
                      np.array([1], dtype=np.float32), np.array([1], dtype=np.int32),
                      np.array([True]), np.array([object()], dtype=object)):
            with self.assertRaises((TypeError, ValueError)):
                dumps(value)
        with self.assertRaises(TypeError):
            loads("{}")

    def test_unknown_tags_duplicate_keys_and_invalid_metadata_rejected(self):
        for value in ({"__evil__": "x"}, {"__ndarray__": "forged"}):
            with self.assertRaises(ValueError):
                dumps(value)
        for raw in (b'{"a":1,"a":2}', b'{"__evil__":"x"}'):
            with self.assertRaises(ValueError):
                loads(raw)
        original = json.loads(dumps(np.array([1.0], dtype=np.float64)))
        for key, value in (("dtype", "|O"), ("dtype", ">f8"), ("shape", [-1]),
                           ("shape", [True]), ("shape", [2]), ("byteorder", "big"),
                           ("order", "F"), ("__ndarray__", "not-base64!"), ("extra", 1)):
            malformed = copy.deepcopy(original)
            malformed[key] = value
            with self.assertRaises(ValueError):
                loads(json.dumps(malformed).encode())

    def test_npz_uint8_payload_roundtrip_no_pickle_and_no_overwrite(self):
        state = {"clock": 10, "rng": np.random.default_rng(12).bit_generator.state,
                 "field": np.arange(8, dtype=np.float64)}
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "checkpoint.npz"
            checkpoint_npz(target, state)
            restored = load_checkpoint_npz(target)
            self.assertEqual(state_hash(restored), state_hash(state))
            with np.load(target, allow_pickle=False) as archive:
                self.assertEqual(archive.files, ["payload"])
                self.assertEqual(archive["payload"].dtype, np.uint8)
            before = target.read_bytes()
            with self.assertRaises(FileExistsError):
                checkpoint_npz(target, {"clock": 999})
            self.assertEqual(target.read_bytes(), before)

    def test_bad_checkpoint_shape_or_object_payload_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "bad.npz"
            np.savez(target, payload=np.array([[1]], dtype=np.uint8))
            with self.assertRaises(ValueError):
                load_checkpoint_npz(target)
            np.savez(target, payload=np.array([object()], dtype=object))
            with self.assertRaises(ValueError):
                load_checkpoint_npz(target)

    def test_atomic_write_failure_preserves_previous_projection_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "latest.json"
            atomic_write(target, b'{"commit_seq":1}')
            with patch("world2.codec.os.replace", side_effect=OSError("injected rename failure")):
                with self.assertRaises(OSError):
                    atomic_write(target, b'{"commit_seq":2}')
            self.assertEqual(target.read_bytes(), b'{"commit_seq":1}')
            self.assertEqual(sorted(p.name for p in Path(directory).iterdir()), ["latest.json"])


if __name__ == "__main__":
    unittest.main()
