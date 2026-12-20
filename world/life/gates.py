"""Life layer v1 gates (LC-G1..G8) and the plan-check table (企劃對照).

Reads a run directory written by world.life.run. Gates are new; no existing gate is touched.
Author: Grok Bot ALife Project - Andreeva, 2026-11-30.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import mean, median, pstdev

import numpy as np

from world.life.model import CELL_RUN, LifeWorld, load_cell_samples, load_profile, pval


def read_events(run: Path):
    with open(run / "events.jsonl") as f:
        for line in f:
            yield json.loads(line)


def calibration(seed: int = 7, steps: int = 900) -> dict:
    """LC-G4: damage-free, saturating substrate, no commands; doubling = age at division."""
    prof = load_profile()
    prof["commands"] = []
    ov = {"substrate_init": 1.0e6, "damage_lambda_per_min": 0.0, "toxin_lambda_center_per_min": 0.0,
          "move_prob": 0.0}
    ages, parts = [], []
    emit = lambda ev: (ages.append(ev["age_s"]), parts.append(ev["partition"])) if ev["ev"] == "division" else None
    w = LifeWorld(prof, seed, emit=emit, overrides=ov)
    w.seed_founders()
    for _ in range(steps):
        w.tick()
    ages_after_first = ages  # founders start at mass 1, same as newborns
    return {"seed": seed, "steps": steps, "n_divisions": len(ages), "doubling_median_s": median(ages),
            "doubling_mean_s": mean(ages), "doubling_sd_s": pstdev(ages), "doubling_cv": pstdev(ages) / mean(ages),
            "partition_mean": mean(parts), "partition_sd": pstdev(parts), "overrides": ov,
            "note": "dt = 60 s, so division ages are quantised to 60 s"}


def analyse(run: Path) -> dict:
    prof = json.loads((run / "config.json").read_text())["profile"]
    res = json.loads((run / "run_result.json").read_text())
    i0, i1, j0, j1 = pval(prof, "toxin_box")
    born, dead, last_t = {}, {}, {}
    bad = []
    div_age = {"old": [], "new": [], "founder": []}
    dmg_gain_out = []
    pairs = []
    sen_by_pole = {"old": 0, "new": 0, "founder": 0}
    sen_in_box = 0
    lat, bur = [], []
    alive_ids = set()
    infected_at = {}
    children_of = {}
    for ev in read_events(run):
        e = ev["ev"]
        if e == "birth":
            i = ev["id"]
            if i in born:
                bad.append(f"duplicate id {i}")
            par = ev["parent"]
            if par is not None:
                # the parent must have ended by division in this same tick, listing this child
                if dead.get(par) != ("division", ev["t"]) or i not in children_of.get(par, ()):
                    bad.append(f"birth of {i}: parent {par} did not divide at t={ev['t']}")
            born[i] = ev
            alive_ids.add(i)
        elif e in ("division", "death", "infection", "lysis"):
            i = ev["id"]
            if i in dead:
                bad.append(f"event {e} after end of {i}")
            if i not in born:
                bad.append(f"event {e} for unknown {i}")
            if e == "infection":
                infected_at[i] = ev["t"]
                lat.append(ev["latent_s"]); bur.append(ev["burst"])
            if e == "division":
                b = born[i]
                inbox = i0 <= b["x"] < i1 and j0 <= b["y"] < j1
                if not inbox:
                    div_age[b["pole"]].append(ev["age_s"])
                    dmg_gain_out.append(ev["D"] - b["D"])
                pairs.append(ev["children"])
                children_of[i] = tuple(ev["children"])
                dead[i] = ("division", ev["t"])
                alive_ids.discard(i)
            if e == "death":
                if "cause" not in ev or ev["cause"] not in ("starvation", "senescence", "lysis"):
                    bad.append(f"death without cause {i}")
                if ev["cause"] == "senescence":
                    sen_by_pole[born[i]["pole"]] += 1
                    if i0 <= ev["x"] < i1 and j0 <= ev["y"] < j1:
                        sen_in_box += 1
                dead[i] = ("death", ev["t"])
                alive_ids.discard(i)
    share = []
    for o, n in pairs:
        do, dn = born[o]["D"], born[n]["D"]
        if do + dn > 1e-6:
            share.append(do / (do + dn))
    out = {
        "n_born": len(born), "n_ended": len(dead), "n_alive_end": len(alive_ids), "integrity_errors": bad[:20],
        "n_integrity_errors": len(bad),
        "div_age_mean_s": {k: (mean(v) if v else None) for k, v in div_age.items()},
        "div_age_n": {k: len(v) for k, v in div_age.items()},
        "damage_gain_per_generation_outside_toxin": (mean(dmg_gain_out) if dmg_gain_out else None),
        "old_share_of_damage": (mean(share) if share else None), "old_share_n": len(share),
        "senescence_by_pole": sen_by_pole, "senescence_in_toxin_box": sen_in_box,
        "latent_s_min": min(lat) if lat else None, "latent_s_max": max(lat) if lat else None,
        "burst_min": min(bur) if bur else None, "burst_max": max(bur) if bur else None, "n_infections": len(lat),
        "starvation_hazard_fit_per_h": (res["starve_hazard_deaths"] / (res["starve_exposure_ticks"] * prof["dt_s"] / 3600.0)
                                         if res["starve_exposure_ticks"] else None),
        "starve_hazard_deaths": res["starve_hazard_deaths"],
        "starve_exposure_agent_h": res["starve_exposure_ticks"] * prof["dt_s"] / 3600.0,
    }
    return out


def gates(run: Path, cal: dict, an: dict, repeat_hash=None, xplat_hash=None) -> dict:
    res = json.loads((run / "run_result.json").read_text())
    c = res["counts"]
    G = {}
    G["LC-G1"] = {"criterion": "material and pathogen ledgers close every tick, max relative error <= 1e-9",
                  "measured": {"material": res["ledger"]["max_rel_err"], "pathogen": res["vledger"]["max_rel_err"]},
                  "status": "PASS" if max(res["ledger"]["max_rel_err"], res["vledger"]["max_rel_err"]) <= 1e-9 else "FAIL"}
    det = {"main": res["final_state_hash"], "repeat_same_machine": repeat_hash, "other_machine": xplat_hash}
    st = "PENDING"
    if repeat_hash is not None:
        st = "PASS" if repeat_hash == res["final_state_hash"] else "FAIL"
        if xplat_hash is not None and xplat_hash != res["final_state_hash"]:
            st = "FAIL"
        elif xplat_hash is None:
            st += " (same machine only; cross-machine pending)"
    G["LC-G2"] = {"criterion": "same seed twice -> same final state hash; Mac and Jetson CPU identical", "measured": det, "status": st}
    G["LC-G3"] = {"criterion": "ids unique, every death has a cause, no event after an individual ends, parents alive at division",
                  "measured": {"errors": an["n_integrity_errors"], "examples": an["integrity_errors"]},
                  "status": "PASS" if an["n_integrity_errors"] == 0 else "FAIL"}
    lo, hi = 6306 * 0.95, 6306 * 1.05
    G["LC-G4"] = {"criterion": "calibration run (no damage, saturating substrate): median doubling within 6306 s +/- 5%",
                  "measured": {"median_s": cal["doubling_median_s"], "n": cal["n_divisions"]},
                  "status": "PASS" if lo <= cal["doubling_median_s"] <= hi else "FAIL"}
    da = an["div_age_mean_s"]
    share = an["old_share_of_damage"]
    ok5 = da["old"] is not None and da["new"] is not None and da["old"] > da["new"] and share is not None and abs(share - 0.63) <= 0.0063
    G["LC-G5"] = {"criterion": "old-pole daughters divide slower than new-pole (outside toxin box); old share of damage = 0.63 +/- 1%",
                  "measured": {"old_mean_doubling_s": da["old"], "new_mean_doubling_s": da["new"], "old_share": share},
                  "status": "PASS" if ok5 else "FAIL"}
    fit = an["starvation_hazard_fit_per_h"]
    G["LC-G6"] = {"criterion": "starvation hazard fit within 0.018/h +/- 25% (self-consistency, not independent validation)",
                  "measured": {"fit_per_h": fit, "deaths": an["starve_hazard_deaths"], "exposure_agent_h": an["starve_exposure_agent_h"]},
                  "status": "PASS" if fit is not None and abs(fit - 0.018) <= 0.25 * 0.018 else "FAIL"}
    ok7 = an["n_infections"] > 0 and an["latent_s_min"] >= 21 * 60 - 1e-6 and an["latent_s_max"] <= 35 * 60 + 1e-6 \
        and an["burst_min"] >= 12 and an["burst_max"] <= 150
    G["LC-G7"] = {"criterion": "all latent periods in 21-35 min and bursts in 12-150 (self-consistency)",
                  "measured": {k: an[k] for k in ("latent_s_min", "latent_s_max", "burst_min", "burst_max", "n_infections")},
                  "status": "PASS" if ok7 else "FAIL"}
    ok8 = c["births"] > 0 and all(c[f"death_{k}"] > 0 for k in ("starvation", "senescence", "lysis")) and c["infections"] > 0
    G["LC-G8"] = {"criterion": "births, all three death causes and infections all observed", "measured": c,
                  "status": "PASS" if ok8 else "FAIL"}
    return G


def plan_check(run: Path, cal: dict, an: dict) -> list:
    prof = json.loads((run / "config.json").read_text())["profile"]
    pr = prof["params"]
    dbl, vlf = load_cell_samples()
    cell_cv = float(np.std(dbl) / np.mean(dbl))
    rows = []

    def row(rule, name, value, typ, source, target, ref, meas, verdict, note=""):
        rows.append({"rule": rule, "name": name, "value": value, "type": typ, "source": source, "plan_target": target,
                     "experimental_ref": ref, "sim_measured": meas, "verdict": verdict, "note": note})

    m = cal["doubling_median_s"]
    row("L01", "最大生長率 / max growth (doubling)", "ln2/6300 s", pr["doubling_ref_s"]["type"], pr["doubling_ref_s"]["source"],
        "6306 s ± 5% (LC-G4)", "syn3A 105 min = 6300 s; cell_sim median 6306 s", f"{m:.0f} s (calibration, n={cal['n_divisions']})",
        "match" if abs(m - 6306) <= 0.05 * 6306 else "deviate")
    cv = cal["doubling_cv"]
    row("L02", "倍增差異 / doubling variability (CV)", "bootstrap cell_sim doubling_s", "MEAS", pr["cell_doubling_sample"]["source"],
        "CV within ×1.5 of cell_sim", f"cell_sim CV {cell_cv:.4f}", f"CV {cv:.4f}",
        "match" if cell_cv / 1.5 <= cv <= cell_cv * 1.5 else "deviate", "extra spread from partition noise (sd 0.008 of birth mass) and 60 s tick quantisation")
    for rid, key, name in (("L03", None, "Monod 攝取 / uptake form"), ("L04", "Ks", "Ks"), ("L05", "yield", "產率 / yield"),
                           ("L06", "maintenance_frac_mu", "維持 / maintenance"), ("L07", "division_mass", "分裂門檻 / division mass")):
        if key is None:
            row(rid, name, "u = Vmax·g·M·S/(Ks+S)", "FORM", "Monod 1949 https://doi.org/10.1146/annurev.mi.03.100149.002103",
                "functional form", "—", "implemented", "assumed-form")
        else:
            row(rid, name, pr[key]["value"], pr[key]["type"], pr[key]["source"], "—", "無直接實驗值 / none", "input", "assumed")
    pm, ps = cal["partition_mean"], cal["partition_sd"]
    row("L08", "分裂比例 / partition fraction", "bootstrap cell_sim volume_left_fraction", "MEAS", pr["partition_sample"]["source"],
        "mean 0.5001, sd 0.0080 (±10%)", f"cell_sim mean {np.mean(vlf):.4f} sd {np.std(vlf):.4f}", f"mean {pm:.4f} sd {ps:.4f}",
        "match" if abs(ps - np.std(vlf)) <= 0.1 * np.std(vlf) and abs(pm - np.mean(vlf)) < 0.002 else "deviate")
    lamg = an["damage_gain_per_generation_outside_toxin"]
    row("L09", "損傷累積 / damage per generation", f"{pr['damage_lambda_per_min']['value']:.3e} /min × activity",
        pr["damage_lambda_per_min"]["type"], "Proenca 2019 Fig 1, https://doi.org/10.1371/journal.pbio.3000266",
        "≤ λΠ = 0.055 per generation (=0.055 at full activity)", "E. coli λ=0.0028/min, Π=19.66 min → 0.055/generation",
        (f"{lamg:.4f} per generation (outside toxin box)" if lamg is not None else "未量測 / not measured"),
        ("match" if lamg is not None and lamg <= 0.055 * 1.05 else "deviate"),
        "above 0.055 when substrate is limiting: more uptake (and damage) per generation goes to maintenance")
    sh = an["old_share_of_damage"]
    row("L10", "損傷分配 / old-pole damage share", 0.63, "LIT", "Proenca 2019 Results §1 (a = 0.37)", "0.63 ± 1% (LC-G5)",
        "0.63", f"{sh:.4f} (n={an['old_share_n']})" if sh is not None else "未量測", "match" if sh is not None and abs(sh - 0.63) <= 0.0063 else "deviate")
    row("L11", "損傷→生長 / damage effect", "g = 1 − D", "ASSUMED", "linear form assumed; Proenca 2019 equations not verified verbatim",
        "—", "—", "input", "assumed")
    da = an["div_age_mean_s"]
    if da["old"] and da["new"]:
        ratio = da["old"] / da["new"]
        meas = f"old {da['old']:.0f} s vs new {da['new']:.0f} s → old slower by {100*(ratio-1):.1f}%"
        verdict = "match (direction)" if ratio > 1 else "deviate"
    else:
        meas, verdict = "未量測 / not measured", "not measured"
    row("L12", "舊極老化 / old-pole aging", "emergent", "LIT (reference)",
        "Stewart 2005 Discussion (~1%/division decline) https://doi.org/10.1371/journal.pbio.0030045; Lindner 2008 (>30% loss with aggregates) https://doi.org/10.1073/pnas.0708931105",
        "old-pole daughters slower (direction)", "old pole slower; ~1% per division; >30% with aggregates", meas, verdict,
        "magnitude not compared: the model reaches a damage equilibrium")
    sp = an["senescence_by_pole"]
    tot = sum(sp.values())
    row("L13", "老化死亡 / senescence death", f"D≥1 for {pr['senescence_arrest_min']['value']:.0f} min", "ASSUMED",
        "Proenca 2019 Fig 4: old lineages become mortal above λ threshold", "old-pole lineages die first under stress",
        "old lineages mortal, new lineages immortal (λ=0.009/min)",
        f"senescence deaths {tot}: old {sp['old']}, new {sp['new']}, founder {sp['founder']}; in toxin box {an['senescence_in_toxin_box']}",
        ("not measured" if not tot else ("match (direction)" if sp["old"] / max(1, sp["old"] + sp["new"]) >= 0.6 else "deviate")),
        "criterion: old-pole share of old+new senescence deaths >= 0.6")
    row("L14", "毒素壓力 / toxin stress", f"{pr['toxin_lambda_center_per_min']['value']:.3e} /min in box", pr["toxin_lambda_center_per_min"]["type"],
        pr["toxin_lambda_center_per_min"]["source"], "2× scaled mortality threshold", "threshold 0.009/min (E. coli) → 1.685e-3/min scaled",
        f"{2*0.009*19.66/105:.3e} /min (input)", "assumed")
    fit = an["starvation_hazard_fit_per_h"]
    row("L15", "飢餓死亡率 / starvation hazard", "0.018 /h", "LIT", "Phaiboun 2015 Fig 1 / 3G https://doi.org/10.1371/journal.pcbi.1004198",
        "0.018/h ± 25% (LC-G6)", "0.018 /h (high density)",
        f"{fit:.4f} /h ({an['starve_hazard_deaths']} deaths / {an['starve_exposure_agent_h']:.0f} agent·h)" if fit else "未量測",
        "match" if fit and abs(fit - 0.018) <= 0.25 * 0.018 else "deviate", "self-consistency: reproduces the input rate")
    row("L16", "飢餓質量下限 / mass floor", 0.5, "ASSUMED", pr["starvation_mass_floor"]["source"], "—", "—", "input", "assumed")
    row("L17", "病原吸附 / adsorption", pr["k_ads_per_particle_min"]["value"], "ASSUMED", pr["k_ads_per_particle_min"]["source"], "—", "—", "input", "assumed")
    row("L18", "潛伏期 / latent period", "21–35 min", "LIT", "Hadas 1997 Fig 2 / Table 1 https://doi.org/10.1099/00221287-143-1-179",
        "all in 21–35 min (LC-G7)", "21 min (GC) – 35 min (Acet)",
        f"{an['latent_s_min']/60:.1f}–{an['latent_s_max']/60:.1f} min (n={an['n_infections']})" if an["n_infections"] else "未量測",
        "match" if an["n_infections"] and an["latent_s_min"] >= 1260 - 1e-6 and an["latent_s_max"] <= 2100 + 1e-6 else "deviate")
    row("L19", "裂解量 / burst size", "12–150", "LIT", "Hadas 1997 Fig 2", "all in 12–150 (LC-G7)", "150 (GC) – 12 (Acet)",
        f"{an['burst_min']}–{an['burst_max']}" if an["n_infections"] else "未量測",
        "match" if an["n_infections"] and an["burst_min"] >= 12 and an["burst_max"] <= 150 else "deviate")
    row("L20", "宿主差異 / host mismatch", "E. coli–T4 data on syn3A-like cells", "ASSUMED", "no syn3A phage data", "—", "—", "—",
        "deviate (known)", "reference species differs")
    for rid, key, name in (("L21", "pathogen_decay_per_min", "病原衰減 / pathogen decay"), ("L22", "recycle_fraction", "死亡回收 / recycling"),
                           ("L23", "substrate_supply_per_tick", "基質供給 / substrate supply"), ("L24", "move_prob", "移動 / movement"),
                           ("L25", "mutation_rate", "突變 / mutation"), ("L27", "founders", "創始 / founders")):
        row(rid, name, pr[key]["value"], pr[key]["type"], pr[key]["source"], "—", "—", "input", "assumed")
    row("L26", "時間步 / time step", "60 s", "ASSUMED", "≤ latent/20, doubling/100", "—",
        "cell_sim P8 uses 1 s steps (ATP<5% for 60 steps): not directly comparable", "—", "reference-only")
    return rows
