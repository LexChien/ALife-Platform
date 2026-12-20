"""Life layer v1 model: coarse-grained individual cells on the W0 environment kernel.

Every rule id (L01..L27) refers to the traceability table in
docs/proposals/world_life_cycle_v1_proposal.md §3. The diffusion kernel is
world.backend.NumpyEnv.step, imported unchanged.
Author: Grok Bot ALife Project - Andreeva, 2026-11-30.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from world.backend import NumpyEnv

ROOT = Path(__file__).resolve().parents[2]
PROFILE_DIR = Path(__file__).resolve().parent / "profiles"
CELL_RUN = ROOT / "runs/cell_sim/20261129_1245/m4_divisions.jsonl"

ST_HEALTHY, ST_INFECTED, ST_DAMAGED = 0, 1, 2
CAUSES = ("starvation", "senescence", "lysis")
POLE = {"founder": 0, "old": 1, "new": 2}
POLE_NAME = {v: k for k, v in POLE.items()}

FIELDS = ("id", "parent", "x", "y", "M", "D", "birth_t", "gen", "vmult", "rmult",
          "pole", "inf", "lysis_t", "burst", "arrest", "D_birth")
DTYPES = {"id": np.int64, "parent": np.int64, "x": np.int16, "y": np.int16, "M": np.float64,
          "D": np.float64, "birth_t": np.int32, "gen": np.int32, "vmult": np.float64,
          "rmult": np.float64, "pole": np.int8, "inf": np.int8, "lysis_t": np.int32,
          "burst": np.int32, "arrest": np.int32, "D_birth": np.float64}


def pval(prof: dict, key: str):
    return prof["params"][key]["value"]


def load_profile(name_or_path: str = "life-ref-64") -> dict:
    p = Path(name_or_path)
    if not p.suffix:
        p = PROFILE_DIR / f"{name_or_path}.json"
    prof = json.loads(p.read_text())
    if prof["params"]["mutation_sigma"]["value"] is None:
        c = json.loads((ROOT / "cell/params/syn3a_core.json").read_text())["constants"]
        prof["params"]["mutation_sigma"]["value"] = float(c["mutation_sigma"]["value"])
    return prof


def load_cell_samples(path: Path = CELL_RUN):
    """Real cell_sim M4 measurements (L02, L08): doubling_s and volume_left_fraction."""
    dbl, vlf = [], []
    with open(path) as f:
        for line in f:
            r = json.loads(line)
            dbl.append(float(r["doubling_s"]))
            vlf.append(float(r["volume_left_fraction"]))
    return np.asarray(dbl), np.asarray(vlf)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class LifeWorld:
    def __init__(self, prof: dict, seed: int, emit=None, cell_samples=None,
                 overrides: Optional[Dict[str, float]] = None):
        self.prof = json.loads(json.dumps(prof))
        for k, v in (overrides or {}).items():
            self.prof["params"][k]["value"] = v
        P = lambda k: pval(self.prof, k)
        self.seed = int(seed)
        self.emit = emit or (lambda ev: None)
        g = self.prof["grid"]
        self.nx, self.ny = int(g["nx"]), int(g["ny"])
        self.dt_s = float(self.prof["dt_s"])
        self.dt_min = self.dt_s / 60.0
        self.env = NumpyEnv(self.nx, self.ny, ["S", "V"])
        self.env.set_field("S", np.full((self.nx, self.ny), float(P("substrate_init"))))
        self.supply_mask = np.ones((self.nx, self.ny), dtype=np.float64)
        i0, i1, j0, j1 = P("toxin_box")
        self.toxin = np.zeros((self.nx, self.ny), dtype=np.float64)
        self.toxin[i0:i1, j0:j1] = 1.0
        if cell_samples is None:
            cell_samples = load_cell_samples()
        self.dbl_samples, self.vlf_samples = cell_samples
        self.dbl_median = float(np.median(self.dbl_samples))
        # L01/L03/L06: substrate uptake needed for net growth mu at saturation, damage free
        self.mu_tick = math.log(2.0) / float(P("doubling_ref_s")) * self.dt_s
        self.Y = float(P("yield"))
        self.m_tick = float(P("maintenance_frac_mu")) * self.mu_tick
        self.vmax_tick = self.mu_tick / self.Y + self.m_tick
        self.lam_tick = float(P("damage_lambda_per_min")) * self.dt_min
        self.tox_lam_tick = float(P("toxin_lambda_center_per_min")) * self.dt_min
        self.p_starve = 1.0 - math.exp(-float(P("starvation_hazard_per_h")) * self.dt_s / 3600.0)
        self.t = 0
        self.next_id = 1
        self.A = {k: np.zeros(0, dtype=DTYPES[k]) for k in FIELDS}
        self.ledger = {"inflow": 0.0, "burn": 0.0, "recycle_loss": 0.0, "decay_S": 0.0, "max_rel_err": 0.0}
        self.vledger = {"seeded": 0.0, "released": 0.0, "adsorbed": 0.0, "decayed": 0.0, "max_rel_err": 0.0}
        self.counts = {"births": 0, "divisions": 0, "infections": 0,
                       **{f"death_{c}": 0 for c in CAUSES}}
        self.starve_exposure_ticks = 0
        self.starve_hazard_deaths = 0
        self.commands = {int(c["t"]): c for c in self.prof.get("commands", [])}

    # ------------------------------------------------------------ helpers
    def rng(self, stream: int) -> np.random.Generator:
        return np.random.Generator(np.random.PCG64(np.random.SeedSequence([self.seed, self.t, stream])))

    @property
    def n(self) -> int:
        return int(self.A["id"].shape[0])

    def _append(self, new: Dict[str, np.ndarray]) -> None:
        for k in FIELDS:
            self.A[k] = np.concatenate([self.A[k], new[k].astype(DTYPES[k])])

    def _keep(self, mask: np.ndarray) -> None:
        for k in FIELDS:
            self.A[k] = self.A[k][mask]

    def _new_ids(self, k: int) -> np.ndarray:
        ids = np.arange(self.next_id, self.next_id + k, dtype=np.int64)
        self.next_id += k
        return ids

    def material_total(self) -> float:
        return self.env.total("S") + float(self.A["M"].sum())

    def seed_founders(self) -> None:
        nf = int(pval(self.prof, "founders"))
        side = int(round(math.sqrt(nf)))
        c0 = self.nx // 2 - side // 2
        r = self.rng(1)
        xs = np.repeat(np.arange(c0, c0 + side), side)[:nf]
        ys = np.tile(np.arange(c0, c0 + side), side)[:nf]
        new = self._blank(nf)
        new["id"] = self._new_ids(nf)
        new["parent"][:] = -1
        new["x"], new["y"] = xs, ys
        new["M"][:] = 1.0
        new["rmult"] = self.dbl_median / r.choice(self.dbl_samples, nf)
        new["vmult"][:] = 1.0
        new["pole"][:] = POLE["founder"]
        self.inflow_material(nf * 1.0, founders=True)
        self._append(new)
        for k in range(nf):
            self._emit_birth(new, k)

    def inflow_material(self, amt: float, founders: bool = False) -> None:
        self.ledger["inflow"] += amt

    def _blank(self, k: int) -> Dict[str, np.ndarray]:
        b = {f: np.zeros(k, dtype=DTYPES[f]) for f in FIELDS}
        b["birth_t"][:] = self.t
        b["lysis_t"][:] = -1
        return b

    def _emit_birth(self, arr, k) -> None:
        self.counts["births"] += 1
        self.emit({"t": self.t, "sim_s": self.t * self.dt_s, "ev": "birth", "id": int(arr["id"][k]),
                   "parent": (int(arr["parent"][k]) if arr["parent"][k] >= 0 else None),
                   "pole": POLE_NAME[int(arr["pole"][k])], "x": int(arr["x"][k]), "y": int(arr["y"][k]),
                   "gen": int(arr["gen"][k]), "M": round(float(arr["M"][k]), 6), "D": round(float(arr["D"][k]), 6),
                   "vmult": round(float(arr["vmult"][k]), 6), "rmult": round(float(arr["rmult"][k]), 6)})

    # ------------------------------------------------------------ commands
    def _apply_command(self, c: dict) -> None:
        a = c["args"]
        if c["name"] == "seed_pathogen":
            self.env.add_at("V", int(a["i"]), int(a["j"]), float(a["amount"]))
            self.vledger["seeded"] += float(a["amount"])
        elif c["name"] == "supply_off":
            self.supply_mask[a["i0"]:a["i1"], a["j0"]:a["j1"]] = 0.0
        elif c["name"] == "supply_on":
            self.supply_mask[a["i0"]:a["i1"], a["j0"]:a["j1"]] = 1.0
        else:
            raise ValueError(f"unknown command {c['name']}")
        self.emit({"t": self.t, "sim_s": self.t * self.dt_s, "ev": "command", "name": c["name"], "args": a})

    # ------------------------------------------------------------ step
    def step(self) -> dict:
        P = lambda k: pval(self.prof, k)
        mat0 = self.material_total()
        v0 = self.env.total("V")
        if self.t in self.commands:
            self._apply_command(self.commands[self.t])
        A = self.A
        # environment (W0 kernel, unchanged): substrate diffusion + masked supply (L23); pathogen (L21)
        self.ledger["decay_S"] += self.env.step("S", float(P("substrate_k_diff")), 0.0, 0.0)
        sup = float(P("substrate_supply_per_tick")) * self.supply_mask
        self.env.N["S"] += sup
        inflow = float(sup.sum())
        self.ledger["inflow"] += inflow
        vdec = self.env.step("V", float(P("pathogen_k_diff")), float(P("pathogen_decay_per_min")) * self.dt_min, 0.0)
        self.vledger["decayed"] += vdec
        n = self.n
        stats = {"t": self.t, "starving": 0}
        if n:
            flat = A["x"].astype(np.int64) * self.ny + A["y"].astype(np.int64)
            S = self.env.N["S"].reshape(-1)
            Sl = S[flat]
            healthy = A["inf"] == 0
            g = np.clip(1.0 - A["D"], 0.0, 1.0)
            monod = Sl / (float(P("Ks")) + Sl)
            # L03 Monod uptake, shared proportionally when a patch cannot meet demand
            demand = self.vmax_tick * A["vmult"] * A["rmult"] * g * A["M"] * monod * healthy
            maint = self.m_tick * A["M"] * healthy
            want = demand
            tot = np.bincount(flat, weights=want, minlength=S.size)
            scale = np.ones_like(tot)
            over = tot > S
            scale[over] = S[over] / tot[over]
            u = want * scale[flat]
            take = np.bincount(flat, weights=u, minlength=S.size)
            S -= take
            np.maximum(S, 0.0, out=S)
            # L06 Pirt maintenance: growth from surplus; deficit consumed from own biomass
            surplus = u - maint
            dM = np.where(surplus >= 0, self.Y * surplus, surplus)
            A["M"] = A["M"] + dM
            self.ledger["burn"] += float((u - dM).sum())
            starving = healthy & (surplus < 0)
            stats["starving"] = int(starving.sum())
            self.starve_exposure_ticks += stats["starving"]
            # L09/L14 damage accumulation
            # intrinsic damage scales with metabolic activity (uptake / max uptake), external toxin damage with time
            umax = self.vmax_tick * A["vmult"] * A["rmult"] * A["M"]
            activity = np.divide(u, umax, out=np.zeros_like(u), where=umax > 0)
            A["D"] = A["D"] + self.lam_tick * activity + self.tox_lam_tick * self.toxin.reshape(-1)[flat]
            arrested = (A["D"] >= 1.0)
            A["arrest"] = np.where(arrested, A["arrest"] + 1, 0)
            r = self.rng(2)
            # L17-L19 infection
            V = self.env.N["V"].reshape(-1)
            Vl = V[flat]
            p_inf = 1.0 - np.exp(-float(P("k_ads_per_particle_min")) * Vl * self.dt_min)
            hit = healthy & (r.random(n) < p_inf)
            if hit.any():
                idx = np.nonzero(hit)[0]
                cnt = np.bincount(flat[idx], minlength=V.size).astype(np.float64)
                ads = np.minimum(cnt, V)
                V -= ads
                self.vledger["adsorbed"] += float(ads.sum())
                gf = np.clip(g[idx] * monod[idx] * A["vmult"][idx] * A["rmult"][idx], 0.0, 1.0)
                lat = P("latent_min_slow") - (P("latent_min_slow") - P("latent_min_fast")) * gf
                bur = np.rint(P("burst_slow") + (P("burst_fast") - P("burst_slow")) * gf).astype(np.int32)
                A["inf"][idx] = 1
                A["lysis_t"][idx] = self.t + np.maximum(1, np.rint(lat / self.dt_min)).astype(np.int32)
                A["burst"][idx] = bur
                for q, k in enumerate(idx):
                    self.counts["infections"] += 1
                    self.emit({"t": self.t, "sim_s": self.t * self.dt_s, "ev": "infection", "id": int(A["id"][k]),
                               "x": int(A["x"][k]), "y": int(A["y"][k]),
                               "latent_s": float(lat[q] * 60.0), "burst": int(bur[q])})
            # deaths: lysis (L18/L19), senescence (L13), starvation (L15/L16)
            u_st = r.random(n)
            lysis = (A["inf"] == 1) & (A["lysis_t"] <= self.t)
            sen = (~lysis) & (A["arrest"] * self.dt_min >= float(P("senescence_arrest_min")))
            st_haz = (~lysis) & (~sen) & starving & (u_st < self.p_starve)
            st_floor = (~lysis) & (~sen) & (~st_haz) & (A["M"] < float(P("starvation_mass_floor")))
            self.starve_hazard_deaths += int(st_haz.sum())
            dead = lysis | sen | st_haz | st_floor
            if dead.any():
                rf = float(P("recycle_fraction"))
                for k in np.nonzero(dead)[0]:
                    cause = "lysis" if lysis[k] else ("senescence" if sen[k] else "starvation")
                    m = float(A["M"][k])
                    S[flat[k]] += rf * m
                    self.ledger["recycle_loss"] += (1.0 - rf) * m
                    ev = {"t": self.t, "sim_s": self.t * self.dt_s, "ev": "death", "id": int(A["id"][k]),
                          "cause": cause, "age_s": float((self.t - A["birth_t"][k]) * self.dt_s),
                          "M": round(m, 6), "D": round(float(A["D"][k]), 6), "x": int(A["x"][k]),
                          "y": int(A["y"][k]), "recycled": round(rf * m, 6)}
                    if cause == "starvation":
                        ev["mode"] = "hazard" if st_haz[k] else "mass_floor"
                    if cause == "lysis":
                        V[flat[k]] += float(A["burst"][k])
                        self.vledger["released"] += float(A["burst"][k])
                        self.emit({"t": self.t, "sim_s": self.t * self.dt_s, "ev": "lysis", "id": int(A["id"][k]),
                                   "released": int(A["burst"][k])})
                    self.counts[f"death_{cause}"] += 1
                    self.emit(ev)
                self._keep(~dead)
            # L07/L08/L10/L25 division
            A = self.A
            div = (A["M"] >= float(P("division_mass"))) & (A["inf"] == 0)
            if div.any():
                idx = np.nonzero(div)[0]
                k = idx.size
                f = r.choice(self.vlf_samples, k)
                old = self._blank(k)
                new = self._blank(k)
                ids = self._new_ids(2 * k)
                old["id"], new["id"] = ids[0::2], ids[1::2]
                share = float(P("damage_old_share"))
                for b, frac, dsh, pole in ((old, f, share, "old"), (new, 1.0 - f, 1.0 - share, "new")):
                    b["parent"] = A["id"][idx]
                    b["x"], b["y"] = A["x"][idx].copy(), A["y"][idx].copy()
                    b["M"] = A["M"][idx] * frac
                    b["D"] = A["D"][idx] * dsh
                    b["D_birth"] = b["D"].copy()
                    b["gen"] = A["gen"][idx] + 1
                    b["pole"][:] = POLE[pole]
                    b["rmult"] = self.dbl_median / r.choice(self.dbl_samples, k)
                    vm = A["vmult"][idx].copy()
                    mut = r.random(k) < float(P("mutation_rate"))
                    vm[mut] *= np.exp(r.normal(0.0, float(P("mutation_sigma")), int(mut.sum())))
                    b["vmult"] = vm
                # new-pole daughter steps to a random neighbour half of the time (bounded walls)
                mv = r.random(k) < 0.5
                dx, dy = self._neighbour(r, k)
                new["x"] = np.where(mv, np.clip(new["x"] + dx, 0, self.nx - 1), new["x"]).astype(np.int16)
                new["y"] = np.where(mv, np.clip(new["y"] + dy, 0, self.ny - 1), new["y"]).astype(np.int16)
                for q, kk in enumerate(idx):
                    self.counts["divisions"] += 1
                    self.emit({"t": self.t, "sim_s": self.t * self.dt_s, "ev": "division", "id": int(A["id"][kk]),
                               "children": [int(old["id"][q]), int(new["id"][q])],
                               "age_s": float((self.t - A["birth_t"][kk]) * self.dt_s),
                               "M": round(float(A["M"][kk]), 6), "D": round(float(A["D"][kk]), 6),
                               "partition": round(float(f[q]), 6)})
                self._keep(~div)
                self._append(old)
                self._append(new)
                for b in (old, new):
                    for q in range(k):
                        self._emit_birth(b, q)
            # L24 movement
            A = self.A
            nn = self.n
            if nn:
                mv = r.random(nn) < float(P("move_prob"))
                dx, dy = self._neighbour(r, nn)
                A["x"] = np.where(mv, np.clip(A["x"] + dx, 0, self.nx - 1), A["x"]).astype(np.int16)
                A["y"] = np.where(mv, np.clip(A["y"] + dy, 0, self.ny - 1), A["y"]).astype(np.int16)
        # ledgers (LC-G1)
        mat1 = self.material_total()
        expect = mat0 + inflow - self._burn_tick_delta() - self._loss_tick_delta()
        err = abs(mat1 - expect) / max(1.0, abs(mat1))
        self.ledger["max_rel_err"] = max(self.ledger["max_rel_err"], err)
        v1 = self.env.total("V")
        vexp = v0 + self._vdelta()
        verr = abs(v1 - vexp) / max(1.0, abs(v1))
        self.vledger["max_rel_err"] = max(self.vledger["max_rel_err"], verr)
        self.t += 1
        stats.update({"n": self.n, "mat_err": err})
        return stats

    def _neighbour(self, r, k):
        d = r.integers(0, 4, k)
        dx = np.select([d == 0, d == 1], [1, -1], 0).astype(np.int16)
        dy = np.select([d == 2, d == 3], [1, -1], 0).astype(np.int16)
        return dx, dy

    # per-tick ledger deltas
    _prev = None

    def _snap_ledger(self):
        return (self.ledger["burn"], self.ledger["recycle_loss"], self.vledger["seeded"],
                self.vledger["released"], self.vledger["adsorbed"], self.vledger["decayed"])

    def _burn_tick_delta(self):
        d = self.ledger["burn"] - self._prev[0]
        return d

    def _loss_tick_delta(self):
        return self.ledger["recycle_loss"] - self._prev[1]

    def _vdelta(self):
        p = self._prev
        return ((self.vledger["seeded"] - p[2]) + (self.vledger["released"] - p[3])
                - (self.vledger["adsorbed"] - p[4]) - (self.vledger["decayed"] - p[5]))

    def tick(self) -> dict:
        self._prev = self._snap_ledger()
        return self.step()

    # ------------------------------------------------------------ hashing / snapshots
    def state_hash(self) -> str:
        h = hashlib.sha256()
        h.update(json.dumps({"t": self.t, "next_id": self.next_id, "seed": self.seed}, sort_keys=True).encode())
        for k in FIELDS:
            h.update(np.ascontiguousarray(self.A[k]).tobytes())
        for s in ("S", "V"):
            h.update(np.ascontiguousarray(self.env.N[s]).tobytes())
        h.update(self.supply_mask.tobytes())
        return h.hexdigest()

    def state_code(self) -> np.ndarray:
        c = np.zeros(self.n, dtype=np.uint8)
        c[self.A["D"] >= 0.5] = ST_DAMAGED
        c[self.A["inf"] == 1] = ST_INFECTED
        return c
