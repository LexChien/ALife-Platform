"""Versioned contracts (Plan 49 §4, §4.1, §5, §9). Schema version is part of every hash."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .canonical import sha256_json
from .units import UnitError, dims

SCHEMA_VERSION = "world.contracts/0.1.0"
CONSERVATION_CLASSES = ("conserved_amount", "intensive", "diagnostic")


class ContractError(ValueError):
    pass


@dataclass(frozen=True)
class FieldSpec:
    name: str
    unit: str
    dtype: str
    shape: Tuple[int, ...]
    value_range: Tuple[float, Optional[float]]
    writer: str
    conservation: str
    missing: str = "forbidden"     # missing values are never filled with 0

    def validate(self) -> None:
        dims(self.unit)
        if self.dtype not in ("float64",):
            raise ContractError(f"{self.name}: dtype {self.dtype} not allowed for authoritative state")
        if self.conservation not in CONSERVATION_CLASSES:
            raise ContractError(f"{self.name}: unknown conservation class")


@dataclass(frozen=True)
class ModelSpec:
    id: str
    version: str
    family: str
    scope: str
    read_set: Tuple[str, ...]
    proposed_write_set: Tuple[str, ...]
    units: Dict[str, str]
    dt_policy: str
    rng_domains: Tuple[str, ...]
    prerequisites: Tuple[str, ...]
    invariants: Tuple[str, ...]


def validate_profile(fields: List[FieldSpec], models: List[ModelSpec]) -> str:
    """Reject double writers, undeclared fields and bad units at profile load (V01).
    Returns the schema hash."""
    names = {}
    for f in fields:
        f.validate()
        if f.name in names:
            raise ContractError(f"duplicate field {f.name}")
        names[f.name] = f
    writers: Dict[str, str] = {}
    for m in models:
        for w in m.proposed_write_set:
            if w not in names:
                raise ContractError(f"model {m.id} writes undeclared field {w}")
            if w in writers and writers[w] != m.id:
                raise ContractError(f"field {w} has two writers: {writers[w]} and {m.id}")
            writers[w] = m.id
        for r in m.read_set:
            if r not in names:
                raise ContractError(f"model {m.id} reads undeclared field {r}")
        for fname, u in m.units.items():
            if fname in names and dims(u) != dims(names[fname].unit):
                raise UnitError(f"model {m.id} declares {fname} in {u}, field is {names[fname].unit}")
    for f in fields:
        if f.conservation == "conserved_amount" and writers.get(f.name) != f.writer:
            raise ContractError(f"field {f.name}: declared writer {f.writer} != model writer {writers.get(f.name)}")
    return sha256_json({"schema_version": SCHEMA_VERSION,
                        "fields": [asdict(f) for f in fields],
                        "models": [asdict(m) for m in models]})


@dataclass
class Transfer:
    transaction_id: str
    from_account: str
    to_account: str
    species: str
    amount: float
    unit: str = "mol"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class StepDelta:
    state_changes: Dict[str, Any] = field(default_factory=dict)
    transfers: List[Transfer] = field(default_factory=list)
    events: List[dict] = field(default_factory=list)
    diagnostics: Dict[str, Any] = field(default_factory=dict)
    applicability: str = "in_scope"


COMMAND_FIELDS = ("schema_version", "idempotency_key", "actor_ref", "branch_id",
                  "expected_revision", "apply_at_tick", "expires_at_tick", "late_policy",
                  "target_ids", "action", "values_with_units", "reason", "experiment_id")


def command_payload(cmd: dict) -> dict:
    """Scientific payload: excludes the external idempotency key and actor display (audit only)."""
    return {k: cmd[k] for k in COMMAND_FIELDS if k not in ("idempotency_key", "actor_ref")}


def logical_command_id(cmd: dict) -> str:
    return "cmd_" + sha256_json(command_payload(cmd))[:24]


def payload_hash(cmd: dict) -> str:
    return sha256_json({k: cmd.get(k) for k in COMMAND_FIELDS})
