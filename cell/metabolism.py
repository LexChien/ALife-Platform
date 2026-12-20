"""L3: deterministic metabolism and the ATP ledger (Plan 44 L3, gate M2)."""
from __future__ import annotations

from typing import Dict

import numpy as np

from .genome_map import GeneTable
from .params import Params
from .state import CellState, founder_lipids


def atp_saturation(params: Params, atp: float) -> float:
    km = params["atp_km"]
    return float(atp / (km + atp)) if atp > 0 else 0.0


def glycolytic_production(params: Params, genes: GeneTable, state: CellState) -> float:
    """ATP molecules per second from glycolysis (syn3A is glycolysis-dominated, C0862)."""
    metabolic = float(state.protein[genes.class_mask("metabolic")].sum())
    glucose_per_s = params["k_glucose_per_transporter_per_s"] * metabolic
    # Glycolysis must invest ATP before it pays back (priming); with no ATP it cannot restart
    # (ASSUMED-TEXTBOOK mechanism, Km ESTIMATE-UNMEASURED). `glucose` in state.extra is the
    # external availability (1 = fed, 0 = starved), used by Plan 45 P7/P8.
    km_p = params["glycolysis_atp_priming_km"]
    prime = state.atp / (km_p + state.atp) if state.atp > 0 else 0.0
    glucose = float(state.extra.get("glucose", 1.0))
    return glucose_per_s * params["atp_per_glucose_glycolysis"] * prime * glucose


def step(params: Params, genes: GeneTable, state: CellState, dt: float,
         costs: Dict[str, float]) -> Dict[str, float]:
    """Apply ATP production and the accumulated costs for this communication step.

    Returns a ledger dict; `closure_error` is the relative imbalance of the
    ATP+ADP pool, which gate M2 requires to stay <= 1%.
    """
    produced = glycolytic_production(params, genes, state) * dt
    maintenance = params["maintenance_atp_per_s"] * dt
    consumed = (costs.get("atp_transcription", 0.0) + costs.get("atp_translation", 0.0)
                + costs.get("atp_lipid", 0.0) + costs.get("atp_replication", 0.0) + maintenance)
    pool_before = state.atp + state.adp
    net = produced - consumed
    new_atp = state.atp + net
    if new_atp < 0.0:
        # ATP cannot go negative: the shortfall is reported, the cell stalls.
        shortfall = -new_atp
        new_atp = 0.0
    else:
        shortfall = 0.0
    new_atp = min(new_atp, pool_before)
    state.atp = new_atp
    state.adp = pool_before - new_atp
    salv = salvage_adenylate(params, state)
    # Closure (fix 2026-11-28): the only adenylate that may enter is the booked salvage import, so the
    # ATP+ADP pool after the step must equal pool_before + imported; salvage ATP is part of the ledger.
    pool_after = state.atp + state.adp
    expected = pool_before + salv["adenylate_imported"]
    closure_error = abs(pool_after - expected) / pool_before if pool_before else 0.0
    return {
        "atp_produced": produced,
        "atp_consumed": consumed + salv["salvage_atp_spent"],
        "atp_maintenance": maintenance,
        "atp_salvage": salv["salvage_atp_spent"],
        "atp_shortfall": shortfall,
        "atp": state.atp,
        "closure_error": closure_error,
        "adenylate_salvaged": salv["adenylate_imported"],
        "medium_adenosine_taken": salv["medium_adenosine_taken"],
        "pi_released": salv["pi_released"],
        "salvage_atp_limited": salv["atp_limited"],
    }


def adenylate_target(params: Params, lipids: float) -> float:
    """ATP+ADP a cell of this size should hold: the founder pool per membrane lipid."""
    return params["adenylate_pool"] * lipids / founder_lipids(params)


def salvage_stoichiometry(params: Params) -> Dict[str, float]:
    """Net change per adenylate salvaged (fix 2026-11-28, Grok Bot ALife Project - Andreeva).

    Route (C0715, Breuer et al. 2019 eLife, JCVI-syn3A nucleotide metabolism):
      import   adenosine(medium) + k ATP -> adenosine(cell) + k ADP + k Pi   (RNS ABC 0008-0011; k ASSUMED-TEXTBOOK)
      PNP      adenosine + Pi -> adenine + ribose-1-P                         (punA/0747)
      PGMT     ribose-1-P -> ribose-5-P                                       (deoB/0733)
      PRPPS    ribose-5-P + ATP -> PRPP + AMP                                 (0831)
      APRT     adenine + PRPP -> AMP + PPi                                    (apt/0413)
      PPA      PPi + H2O -> 2 Pi                                              (0344)
      ADK x2   2 AMP + 2 ATP -> 4 ADP                                         (adk/0651)
    Net: adenosine(medium) + (k+3) ATP -> (k+4) ADP + (k+1) Pi. Adenine moieties, ribose and phosphate
    all balance (checked in tests); the adenylate pool gains exactly one molecule per imported adenosine.
    """
    k = params["salvage_import_atp_per_nucleoside"]
    return {"atp": -(k + 3.0), "adp": k + 4.0, "pi": k + 1.0, "medium_adenosine": -1.0, "adenylate": 1.0}


def salvage_adenylate(params: Params, state: CellState) -> Dict[str, float]:
    """Nucleotide salvage keeps the adenylate pool in step with cell size (added 2026-11-23, fixed 2026-11-28).

    ZH：syn3A 沒有從頭合成核苷酸，只靠回收途徑（C0715）。11-23 版直接把缺額以 ADP 補進細胞、成本標
    0，物質沒有來源。2026-11-28 起改為質量／能量守恆：每補 1 個腺苷酸，從培養基（開放邊界、記帳、
    ASSUMED 不限量）取 1 個 adenosine，並依 salvage_stoichiometry 付 (k+3) ATP、得 (k+4) ADP 與 (k+1) Pi；
    細胞沒有足夠 ATP 時只回收付得起的量。控制律仍是「每膜脂質的腺苷酸量回到創始比例」（ASSUMED）。
    EN: 11-23 added the deficit as ADP from nothing (cost 0). Since 11-28 it is mass/energy conserving:
    each adenylate made takes one adenosine from the medium (open, booked boundary, ASSUMED non-limiting)
    and pays (k+3) ATP for (k+4) ADP and (k+1) Pi; a cell short of ATP salvages only what it can pay for.
    The control law (adenylate per membrane lipid back to the founder ratio) is unchanged (ASSUMED).
    """
    zero = {"adenylate_imported": 0.0, "salvage_atp_spent": 0.0, "medium_adenosine_taken": 0.0,
            "pi_released": 0.0, "atp_limited": False}
    deficit = adenylate_target(params, state.lipids) - (state.atp + state.adp)
    if deficit <= 0.0:
        return zero
    s = salvage_stoichiometry(params)
    n = min(deficit, state.atp / -s["atp"])
    if n <= 0.0:
        return dict(zero, atp_limited=True)
    state.atp += s["atp"] * n
    state.adp += s["adp"] * n
    return {"adenylate_imported": n, "salvage_atp_spent": -s["atp"] * n, "medium_adenosine_taken": n,
            "pi_released": s["pi"] * n, "atp_limited": n < deficit}
