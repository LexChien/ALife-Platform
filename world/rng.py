"""Counter-based random streams (Plan 49 §9, §10.1).

Draw = f(scientific_seed, domain, counter). Independent of UI, wall time,
worker start order and of how many draws other domains made. The checkpoint
needs only (seed, algorithm); counters are the logical event indices.
"""
from __future__ import annotations

import hashlib

import numpy as np

ALGORITHM = "numpy.Philox4x64-10/key=sha256(seed|domain)[:16]/counter=(c,0,0,0)"


def _key(seed: int, domain: str) -> int:
    d = hashlib.sha256(f"{int(seed)}|{domain}".encode()).digest()
    return int.from_bytes(d[:16], "little")


class Streams:
    def __init__(self, seed: int):
        self.seed = int(seed)

    def generator(self, domain: str, counter: int) -> np.random.Generator:
        if counter < 0:
            raise ValueError("counter must be >= 0")
        bg = np.random.Philox(key=_key(self.seed, domain),
                              counter=np.array([counter, 0, 0, 0], dtype=np.uint64))
        return np.random.Generator(bg)

    def uniform(self, domain: str, counter: int, n: int) -> np.ndarray:
        return self.generator(domain, counter).random(n)

    def integers(self, domain: str, counter: int, high: int, n: int) -> np.ndarray:
        return self.generator(domain, counter).integers(0, high, n)

    def to_dict(self) -> dict:
        return {"seed": self.seed, "algorithm": ALGORITHM}
