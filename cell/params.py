"""L0: parameter loading with mandatory provenance (Plan 44 section 4)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict

PARAM_DIR = Path(__file__).resolve().parent / "params"
UNSOURCED_TAGS = ("ESTIMATE-UNMEASURED",)
ASSUMED_TAGS = ("ASSUMED-TEXTBOOK", "DERIVED", "ASSUMED", "CALIBRATED")


@dataclass
class Params:
    """Flat parameter set plus the provenance of every value."""

    meta: Dict[str, Any]
    constants: Dict[str, Dict[str, Any]]
    gene_classes: Dict[str, Dict[str, Any]]

    def __getitem__(self, key: str) -> float:
        return float(self.constants[key]["value"])

    def source(self, key: str) -> str:
        return str(self.constants[key]["source"])

    def unsourced_keys(self) -> list:
        return sorted(k for k, v in self.constants.items()
                      if any(t in str(v["source"]) for t in UNSOURCED_TAGS))

    def assumed_keys(self) -> list:
        # A value tagged both ESTIMATE-UNMEASURED and ASSUMED counts as unmeasured only
        # (the more conservative class), so the three classes never overlap.
        unsourced = set(self.unsourced_keys())
        return sorted(k for k, v in self.constants.items()
                      if k not in unsourced and any(t in str(v["source"]) for t in ASSUMED_TAGS))

    def literature_keys(self) -> list:
        bad = set(self.unsourced_keys()) | set(self.assumed_keys())
        return sorted(k for k in self.constants if k not in bad)

    def provenance_report(self) -> Dict[str, Any]:
        n = len(self.constants)
        unsourced = self.unsourced_keys()
        assumed = self.assumed_keys()
        return {
            "n_constants": n,
            "n_literature": len(self.literature_keys()),
            "n_assumed": len(assumed),
            "n_estimate_unmeasured": len(unsourced),
            "fraction_estimate_unmeasured": (len(unsourced) / n) if n else 0.0,
            "estimate_unmeasured_keys": unsourced,
            "assumed_keys": assumed,
        }


FROZEN_PARAMS_FILE = "run_params.json"


def load_params(name: str = "syn3a_core", path: Path | str | None = None) -> Params:
    path = Path(path) if path is not None else PARAM_DIR / f"{name}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    constants = data["constants"]
    for key, entry in constants.items():
        if "value" not in entry or "source" not in entry or not str(entry["source"]).strip():
            raise ValueError(f"parameter {key} has no source; Plan 44 section 4 forbids unsourced parameters")
    return Params(meta=data.get("meta", {}), constants=constants, gene_classes=data.get("gene_classes", {}))


def freeze_params(run_dir: Path | str, name: str = "syn3a_core") -> Dict[str, Any]:
    """Copy the parameter file byte-for-byte into the run directory (fix 2026-11-28, Plan 49 G10).

    The run and its report then read only this frozen copy, never the current defaults. If the run
    already holds a frozen copy (restart), it is kept and its hash returned.
    """
    import hashlib
    run_dir = Path(run_dir)
    dst = run_dir / FROZEN_PARAMS_FILE
    if not dst.exists():
        dst.write_bytes((PARAM_DIR / f"{name}.json").read_bytes())
    raw = dst.read_bytes()
    return {"file": FROZEN_PARAMS_FILE, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
            "source": str((PARAM_DIR / f"{name}.json").relative_to(PARAM_DIR.parents[1]))}


def load_frozen_params(run_dir: Path | str) -> Params | None:
    """The run's frozen parameters, or None if the run predates freezing (then gates must not guess)."""
    f = Path(run_dir) / FROZEN_PARAMS_FILE
    return load_params(path=f) if f.exists() else None
