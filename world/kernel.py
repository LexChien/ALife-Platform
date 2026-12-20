"""Single-writer D0 world kernel (Plan 49 §4, §6 fixed phases, §7, §9, §10).

Phases per tick (Plan 49 §6, proposal; phases 3-6 are disabled in D0 because no
organisms are enabled - D0 must not fake life, Plan 49 §14):
 1 commands at boundary   2 environment (pulses, source, diffusion, decay)
 3-6 disabled             7 invariants + ledger closure + durable commit
 8 checkpoint (publication barrier: state frozen at the committed boundary)
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import time
from fractions import Fraction
from typing import Dict, List, Optional

import numpy as np

from .backend import make_backend
from .budget import BudgetMonitor
from .canonical import GENESIS, array_bytes, canonical_json, chain, sha256_json
from .clock import Clock
from .contracts import (SCHEMA_VERSION, FieldSpec, ModelSpec, Transfer, logical_command_id,
                        payload_hash, validate_profile)
from .journal import Journal, read_checkpoint, write_checkpoint
from .ledger import Ledger
from .registry import EntityRegistry
from .rng import Streams
from .units import UnitError, to_si

PHASES_ENABLED = {1: "commands", 2: "environment", 3: None, 4: None, 5: None, 6: None,
                  7: "validate_commit", 8: "checkpoint"}


class InvariantStop(RuntimeError):
    pass


def profile_specs(cfg: dict):
    nx, ny = cfg["grid"]["nx"], cfg["grid"]["ny"]
    sp = sorted(cfg["species"])
    fields = [FieldSpec(f"N_{s}", "mol", "float64", (nx, ny), (0.0, None), "env.diffusion",
                        "conserved_amount") for s in sp]
    models = [ModelSpec("env.diffusion", "0.1.0", "environment", "D0 bounded-2D grid",
                        tuple(f"N_{s}" for s in sp), tuple(f"N_{s}" for s in sp),
                        {f"N_{s}": "mol" for s in sp}, "fixed tick; 4k+lambda*dt<=1",
                        ("env.init", "env.pulse"), (), ("nonnegative", "finite", "ledger_closure"))]
    return fields, models


class World:
    def __init__(self, cfg: dict, run_dir: str, budget_doc: dict, backend: Optional[str] = None,
                 audit=None):
        self.cfg = cfg
        self.run_dir = run_dir
        self.backend_name = backend or cfg["backend"]
        self.audit = audit or (lambda *a, **k: None)
        self.species = sorted(cfg["species"])
        g = cfg["grid"]
        self.nx, self.ny, self.dx = int(g["nx"]), int(g["ny"]), float(g["dx_m"])
        self.fields, self.models = profile_specs(cfg)
        self.schema_hash = validate_profile(self.fields, self.models)
        tick_s = Fraction(cfg["clock"]["tick_seconds"])
        self.clock = Clock(tick_s, int(cfg["clock"]["max_ticks"]))
        self.dt = float(tick_s)
        self.streams = Streams(cfg["seed"])
        self.k, self.lam_dt, self.src = {}, {}, {}
        for s in self.species:
            p = cfg["species"][s]
            D = to_si(p["D"][0], p["D"][1], "m2/s")
            lam = to_si(p["lambda"][0], p["lambda"][1], "1/s")
            self.k[s] = D * self.dt / self.dx ** 2
            self.lam_dt[s] = lam * self.dt
            self.src[s] = to_si(p["source_per_cell"][0], p["source_per_cell"][1], "mol/s")
            if 4 * self.k[s] + self.lam_dt[s] > 1.0:
                raise ValueError(f"{s}: 4k+lambda*dt = {4*self.k[s]+self.lam_dt[s]} > 1 (unstable/negative)")
        self.env = make_backend(self.backend_name, self.nx, self.ny, self.species)
        self.registry = EntityRegistry(capacity=0 + 1)
        self.journal = Journal(os.path.join(run_dir, "journal.sqlite"))
        self.ckpt_dir = os.path.join(run_dir, "checkpoints")
        self.budget = BudgetMonitor(budget_doc, run_dir)
        self.commit_interval = int(cfg["commit_interval"])
        self.ckpt_interval = int(cfg["checkpoint_interval"])
        if self.ckpt_interval % self.commit_interval:
            raise ValueError("checkpoint_interval must be a multiple of commit_interval")
        self.seq = 0
        self.event_chain = GENESIS
        self.inbox: Dict[str, dict] = {}
        self.by_key: Dict[str, str] = {}
        self._ev_buf: List[tuple] = []
        self._led_buf: List[tuple] = []
        self._cmd_dirty: set = set()
        self.verify_until = -1
        self.verified_commits = 0
        self.step_ms: List[float] = []
        self.commit_ms: List[float] = []
        self.status = "RUNNING"
        self.stop_reason = None
        self.last_totals: Dict[str, float] = {}
        self.crash = None  # fault injection (tick, point); SIGKILLs this process by its own PID

    def _maybe_crash(self, point: str) -> None:
        if self.crash and self.crash[0] == self.clock.tick and self.crash[1] == point:
            self.audit("fault_injection_sigkill", tick=self.clock.tick, point=point, pid=os.getpid())
            import signal
            os.kill(os.getpid(), signal.SIGKILL)

    # ---------- events ----------
    def emit(self, etype: str, phase: int, payload: dict, entity_ids=(), causation=None) -> None:
        self.seq += 1
        ev = {"branch": self.cfg["branch_id"], "seq": self.seq, "tick": self.clock.tick, "phase": phase,
              "type": etype, "entity_ids": list(entity_ids), "payload": payload, "causation": causation}
        self.event_chain = chain(self.event_chain, ev)
        self._ev_buf.append((self.seq, self.clock.tick, canonical_json(ev)))

    # ---------- state hash ----------
    def state_hash(self) -> str:
        h = hashlib.sha256()
        header = {"schema": self.schema_hash, "tick": self.clock.tick, "species": self.species,
                  "shape": [self.nx, self.ny], "src": self.src, "seq": self.seq,
                  "ledger": {k: v for k, v in self.ledger.to_dict().items() if k in ("cum_in", "cum_out", "initial")},
                  "inbox": sha256_json(self._inbox_state())}
        h.update(canonical_json(header).encode())
        for s in self.species:
            h.update(array_bytes(self.env.get_field(s)))
        return h.hexdigest()

    def _inbox_state(self) -> dict:
        return {lid: {"status": v["status"], "cmd": v["cmd_sci"]} for lid, v in sorted(self.inbox.items())}

    # ---------- init ----------
    def init_fresh(self) -> None:
        cell_area = self.dx ** 2
        for idx, s in enumerate(self.species):
            p = self.cfg["species"][s]
            mean = to_si(p["init_mean"][0], p["init_mean"][1], "mol")
            u = self.streams.uniform("env.init", idx, self.nx * self.ny).reshape(self.nx, self.ny)
            self.env.set_field(s, mean * (0.5 + u))
        self.last_totals = {s: self.env.total(s) for s in self.species}
        self.ledger = Ledger(self.species, self.last_totals)
        self.emit("world_initialized", 0, {"profile_id": self.cfg["profile_id"], "schema_hash": self.schema_hash,
                                           "initial_totals_mol": dict(self.last_totals),
                                           "organisms_enabled": False, "cell_area_m2": cell_area})
        for i, cmd in enumerate(self.cfg.get("commands", [])):
            self.submit(cmd)
        self.commit(force=True)

    # ---------- commands (Plan 49 §9) ----------
    def submit(self, cmd: dict) -> dict:
        key = cmd["idempotency_key"]
        ph = payload_hash(cmd)
        if key in self.by_key:
            prev = self.inbox[self.by_key[key]]
            if prev["payload_hash"] == ph:
                self.audit("command_duplicate_same_payload", key=key, logical_id=self.by_key[key])
                return dict(prev["receipt"], duplicate=True)
            self.audit("command_rejected_key_reuse", key=key)
            return {"status": "rejected", "reason": "idempotency_key reused with a different payload",
                    "idempotency_key": key}
        lid = logical_command_id(cmd)
        reason = self._validate_cmd(cmd)
        sci = {k: cmd[k] for k in ("action", "apply_at_tick", "expires_at_tick", "late_policy",
                                   "values_with_units", "target_ids", "reason", "experiment_id")}
        status = "rejected" if reason else "scheduled"
        receipt = {"logical_id": lid, "status": status, "reason": reason, "received_tick": self.clock.tick}
        self.inbox[lid] = {"status": status, "cmd": cmd, "cmd_sci": sci, "payload_hash": ph,
                           "receipt": receipt, "key": key}
        self.by_key[key] = lid
        self.emit("command_" + status, 1, {"logical_id": lid, "reason": reason, "command": sci})
        self._cmd_dirty.add(lid)
        # scheduled ACK only after the pending command is durable
        self._flush_commands()
        self.audit("command_ack", key=key, logical_id=lid, status=status)
        return dict(receipt)

    def _validate_cmd(self, cmd: dict) -> Optional[str]:
        if cmd.get("schema_version") != SCHEMA_VERSION:
            return "incompatible schema_version"
        if cmd.get("branch_id") != self.cfg["branch_id"]:
            return "wrong branch"
        if cmd.get("expected_revision") != self.cfg["config_revision"]:
            return "stale expected_revision"
        at, exp = int(cmd["apply_at_tick"]), int(cmd["expires_at_tick"])
        if at <= self.clock.tick:
            return "apply_at_tick not in the future (late_policy=%s)" % cmd.get("late_policy")
        if exp < at:
            return "expires before apply"
        v = cmd["values_with_units"]
        try:
            if cmd["action"] == "set_source_rate":
                if v["species"] not in self.species:
                    return "unknown species"
                if to_si(v["rate"][0], v["rate"][1], "mol/s") < 0:
                    return "negative rate"
            elif cmd["action"] == "add_pulse":
                if v["species"] not in self.species:
                    return "unknown species"
                i, j = v["cell"]
                if not (0 <= i < self.nx and 0 <= j < self.ny):
                    return "cell outside grid"
                if to_si(v["amount"][0], v["amount"][1], "mol") < 0:
                    return "negative amount"
            else:
                return "unknown action"
        except UnitError as e:
            return f"unit error: {e}"
        return None

    def _flush_commands(self) -> None:
        if self.clock.tick <= self.verify_until:
            self._cmd_dirty.clear()
            return
        rows = [(lid, self.inbox[lid]["key"], self.inbox[lid]["payload_hash"], self.inbox[lid]["status"],
                 canonical_json(self.inbox[lid]["receipt"])) for lid in sorted(self._cmd_dirty)]
        self.journal.commit_batch([], [], [], rows, None)
        self._cmd_dirty.clear()

    def _apply_commands(self, transfers: List[Transfer]) -> None:
        t = self.clock.tick
        for lid in sorted(self.inbox):
            c = self.inbox[lid]
            if c["status"] != "scheduled" or int(c["cmd"]["apply_at_tick"]) != t:
                continue
            cmd, v = c["cmd"], c["cmd"]["values_with_units"]
            if t > int(cmd["expires_at_tick"]):
                c["status"], c["receipt"] = "rejected", dict(c["receipt"], status="rejected", reason="expired")
                self.emit("command_rejected", 1, {"logical_id": lid, "reason": "expired"})
            elif cmd["action"] == "set_source_rate":
                old = self.src[v["species"]]
                self.src[v["species"]] = to_si(v["rate"][0], v["rate"][1], "mol/s")
                c["status"] = "applied"
                self.emit("command_applied", 1, {"logical_id": lid, "species": v["species"],
                                                 "old_rate_mol_s": old, "new_rate_mol_s": self.src[v["species"]]})
            elif cmd["action"] == "add_pulse":
                amt = to_si(v["amount"][0], v["amount"][1], "mol")
                i, j = v["cell"]
                self.env.add_at(v["species"], i, j, amt)
                transfers.append(Transfer(self.ledger.next_tx(t), "source:external:" + v["species"],
                                          "grid:" + v["species"], v["species"], amt))
                c["status"] = "applied"
                self.emit("command_applied", 1, {"logical_id": lid, "species": v["species"], "cell": [i, j],
                                                 "amount_mol": amt})
            if c["status"] == "applied":
                c["receipt"] = dict(c["receipt"], status="applied", applied_tick=t)
            self._cmd_dirty.add(lid)

    # ---------- step ----------
    def step(self) -> None:
        t0 = time.perf_counter()
        t = self.clock.advance()
        before = dict(self.last_totals)
        transfers: List[Transfer] = []
        self._apply_commands(transfers)                                   # phase 1
        pc = self.cfg["pulses"]                                            # phase 2
        g = self.streams.generator("env.pulse", t)
        if g.random() < pc["prob_per_tick"]:
            s = self.species[int(g.integers(0, len(self.species)))]
            i, j = int(g.integers(0, self.nx)), int(g.integers(0, self.ny))
            amt = to_si(pc["amount_mean"][0], pc["amount_mean"][1], "mol") * (0.5 + float(g.random()))
            self.env.add_at(s, i, j, amt)
            transfers.append(Transfer(self.ledger.next_tx(t), "source:external:" + s, "grid:" + s, s, amt))
            self.emit("resource_pulse", 2, {"species": s, "cell": [i, j], "amount_mol": amt})
        ncell = self.nx * self.ny
        for s in self.species:
            src_cell = self.src[s] * self.dt
            out_amt = self.env.step(s, self.k[s], self.lam_dt[s], src_cell)
            if src_cell:
                transfers.append(Transfer(self.ledger.next_tx(t), "source:external:" + s, "grid:" + s, s,
                                          src_cell * ncell))
            if out_amt:
                transfers.append(Transfer(self.ledger.next_tx(t), "grid:" + s, "sink:export:" + s, s, out_amt))
        after = {s: self.env.total(s) for s in self.species}              # phase 7
        rec = self.ledger.close_step(t, before, after, transfers)
        self._led_buf.append((t, canonical_json(rec)))
        self.last_totals = after
        mn, fin = self.env.min_value(), self.env.all_finite()
        self.step_ms.append((time.perf_counter() - t0) * 1e3)
        if not rec["ok"] or mn < 0.0 or not fin:
            self.emit("invariant_violation", 7, {"ledger_ok": rec["ok"], "min_value": mn if math.isfinite(mn) else None,
                                                 "finite": fin})
            self.status, self.stop_reason = "FAIL_INVARIANT", "invariant_violation"
            self.commit(force=True)
            raise InvariantStop(self.stop_reason)
        if t % self.commit_interval == 0:
            self.commit()
        self._maybe_crash("after_step")

    # ---------- commit / checkpoint ----------
    def commit(self, force: bool = False) -> None:
        t0 = time.perf_counter()
        t = self.clock.tick
        self.env.sync()
        over = None
        if t > self.verify_until and self.status == "RUNNING":
            over = self.budget.check(t, self.env.gpu_peak_mib())
            if over is not None:
                self.emit("budget_exceeded", 7, over)
        sh = self.state_hash()
        self.emit("commit", 7, {"state_hash": sh, "ledger_chain": self.ledger.chain,
                                "totals_mol": dict(self.last_totals)})
        row = (t, sh, self.event_chain, self.ledger.chain, self.seq)
        if t <= self.verify_until:
            stored = self.journal.commit_at(t)
            if stored is None or tuple(stored) != row:
                self.status, self.stop_reason = "FAIL_RECOVERY", f"resimulation mismatch at tick {t}"
                raise InvariantStop(self.stop_reason)
            self.verified_commits += 1
            self._ev_buf.clear(); self._led_buf.clear(); self._cmd_dirty.clear()
            return
        ck = None
        if t % self.ckpt_interval == 0 or force:
            ck = write_checkpoint(self.ckpt_dir, t, {s: self.env.get_field(s) for s in self.species},
                                  self.checkpoint_meta())
            self._maybe_crash("after_ckpt_write")
        cmds = [(lid, self.inbox[lid]["key"], self.inbox[lid]["payload_hash"], self.inbox[lid]["status"],
                 canonical_json(self.inbox[lid]["receipt"])) for lid in sorted(self._cmd_dirty)]
        self.journal.commit_batch([row], self._ev_buf, self._led_buf, cmds, ck)
        self._ev_buf, self._led_buf = [], []
        self._cmd_dirty.clear()
        self.commit_ms.append((time.perf_counter() - t0) * 1e3)
        self.audit("commit", tick=t, checkpoint=ck[1] if ck else None)
        if over is not None:
            self.status, self.stop_reason = "FAIL_BUDGET", f"budget exceeded: {over['limit']}"
            raise InvariantStop(self.stop_reason)

    def checkpoint_meta(self) -> dict:
        return {"clock": self.clock.to_dict(), "phase": "post-7-committed", "rng": self.streams.to_dict(),
                "seq": self.seq, "event_chain": self.event_chain, "ledger": self.ledger.to_dict(),
                "src": self.src, "last_totals": self.last_totals,
                "inbox": {lid: {k: v[k] for k in ("status", "cmd", "cmd_sci", "payload_hash", "receipt", "key")}
                          for lid, v in sorted(self.inbox.items())},
                "registry": self.registry.to_dict(), "schema_hash": self.schema_hash,
                "species": self.species, "shape": [self.nx, self.ny], "backend": self.backend_name,
                "dtype_byte_order": "<f8"}

    # ---------- resume (Plan 49 §10.3 certified_resimulation) ----------
    def resume(self) -> dict:
        last = self.journal.last_commit()
        if last is None:
            raise RuntimeError("nothing committed; cannot resume")
        cks = self.journal.checkpoints()
        tick, name, sha = cks[-1]
        meta, fields = read_checkpoint(self.ckpt_dir, name, sha)
        if meta["backend"] != self.backend_name:
            raise RuntimeError(f"checkpoint backend {meta['backend']} != {self.backend_name}; no silent backend switch")
        if meta["schema_hash"] != self.schema_hash:
            raise RuntimeError("schema mismatch: refuse to resimulate with an incompatible engine")
        self.clock.tick = meta["clock"]["tick"]
        for s in self.species:
            self.env.set_field(s, fields[s] if s in fields else fields["N_" + s])
        self.seq, self.event_chain = meta["seq"], meta["event_chain"]
        self.ledger = Ledger.from_dict(meta["ledger"])
        self.src = {k: float(v) for k, v in meta["src"].items()}
        self.last_totals = {k: float(v) for k, v in meta["last_totals"].items()}
        self.inbox = {lid: dict(v) for lid, v in meta["inbox"].items()}
        self.by_key = {v["key"]: lid for lid, v in self.inbox.items()}
        self.registry = EntityRegistry.from_dict(meta["registry"])
        self.verify_until = last[0]
        orphans = sorted(f for f in os.listdir(self.ckpt_dir)
                         if not any(f.startswith(n) and not f.endswith(".tmp") for _t, n, _s in cks))
        info = {"from_checkpoint_tick": tick, "last_committed_tick": last[0], "orphan_files_ignored": orphans}
        self.audit("resume", **info)
        return info
