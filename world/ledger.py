"""FP64 resource ledger with exact cumulative boundary accounts (Plan 46 §5.2, Plan 49 §7).

Accounts per species: grid:<sp> (world stock), source:external:<sp> (open input
boundary), sink:export:<sp> (open output boundary: first-order loss/export).
Diffusion moves amount between cells of grid:<sp> by paired face fluxes; those
internal moves cancel exactly in construction and are not booked as Transfers.

Closure check, frozen before the run (gate V02):
    |residual| <= atol + rtol * reference_scale
    rtol = 1e-9 (Plan 46 §5.2 per-step relative requirement), atol = 0.0,
    reference_scale = max(|stock_before|, |stock_after|, |inputs|, |outputs|).
Cumulative boundary sums are held as exact rationals of the float64 amounts,
so no rounding of the accounting itself can hide a failure.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Dict, List

from .canonical import GENESIS, chain
from .contracts import Transfer

RTOL = 1e-9
ATOL = 0.0


class Ledger:
    def __init__(self, species: List[str], initial_stock: Dict[str, float]):
        self.species = list(species)
        self.initial = {s: Fraction(float(initial_stock[s])) for s in self.species}
        self.cum_in = {s: Fraction(0) for s in self.species}
        self.cum_out = {s: Fraction(0) for s in self.species}
        self.chain = GENESIS
        self.max_step_rel = 0.0
        self.max_cum_rel = 0.0
        self.violations = 0
        self.tx_counter = 0

    def next_tx(self, tick: int) -> str:
        self.tx_counter += 1
        return f"tx:{tick}:{self.tx_counter}"

    def close_step(self, tick: int, before: Dict[str, float], after: Dict[str, float],
                   transfers: List[Transfer]) -> dict:
        rec = {"tick": tick, "species": {}, "transfers": [t.to_dict() for t in transfers]}
        ok = True
        for s in self.species:
            inp = Fraction(0)
            out = Fraction(0)
            for t in transfers:
                if t.species != s:
                    continue
                if t.unit != "mol":
                    raise ValueError("ledger accepts mol only")
                a = Fraction(float(t.amount))
                if t.to_account == f"grid:{s}" and t.from_account.startswith("source:"):
                    inp += a
                elif t.from_account == f"grid:{s}" and t.to_account.startswith("sink:"):
                    out += a
                else:
                    raise ValueError(f"unbooked transfer route {t.from_account}->{t.to_account}")
            b = Fraction(float(before[s]))
            af = Fraction(float(after[s]))
            residual = af - b - (inp - out)
            scale = max(abs(b), abs(af), abs(inp), abs(out))
            step_rel = float(abs(residual) / scale) if scale > 0 else float(abs(residual) > 0)
            step_ok = abs(residual) <= Fraction(ATOL) + Fraction(RTOL) * scale
            self.cum_in[s] += inp
            self.cum_out[s] += out
            expected = self.initial[s] + self.cum_in[s] - self.cum_out[s]
            cres = af - expected
            cscale = max(abs(self.initial[s]), abs(af), self.cum_in[s], self.cum_out[s])
            cum_rel = float(abs(cres) / cscale) if cscale > 0 else float(abs(cres) > 0)
            cum_ok = abs(cres) <= Fraction(ATOL) + Fraction(RTOL) * cscale
            self.max_step_rel = max(self.max_step_rel, step_rel)
            self.max_cum_rel = max(self.max_cum_rel, cum_rel)
            if not (step_ok and cum_ok):
                ok = False
                self.violations += 1
            rec["species"][s] = {"before": float(before[s]), "after": float(after[s]),
                                 "in": float(inp), "out": float(out),
                                 "step_rel_residual": step_rel, "cum_rel_residual": cum_rel,
                                 "ok": bool(step_ok and cum_ok)}
        rec["ok"] = ok
        self.chain = chain(self.chain, rec)
        return rec

    def to_dict(self) -> dict:
        f = lambda d: {k: {"num": v.numerator, "den": v.denominator} for k, v in d.items()}
        return {"species": self.species, "initial": f(self.initial), "cum_in": f(self.cum_in),
                "cum_out": f(self.cum_out), "chain": self.chain, "max_step_rel": self.max_step_rel,
                "max_cum_rel": self.max_cum_rel, "violations": self.violations,
                "tx_counter": self.tx_counter}

    @classmethod
    def from_dict(cls, d: dict) -> "Ledger":
        g = lambda x: {k: Fraction(v["num"], v["den"]) for k, v in x.items()}
        led = cls(d["species"], {s: 0.0 for s in d["species"]})
        led.initial, led.cum_in, led.cum_out = g(d["initial"]), g(d["cum_in"]), g(d["cum_out"])
        led.chain, led.max_step_rel, led.max_cum_rel = d["chain"], d["max_step_rel"], d["max_cum_rel"]
        led.violations, led.tx_counter = d["violations"], d["tx_counter"]
        return led
