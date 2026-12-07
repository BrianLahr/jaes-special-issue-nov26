"""diagnostic-005 report: AuxIVA identity safeguard and calibration length at 64/32 (D = 96).

Inputs (all in the repository):
  runs/validation-lowlat-64[-CFG]/records/*.json   per-scene records (REF = no suffix)
  runs/diagnostic-004/D96/scores.json              lambda grid for REF
  runs/diagnostic-005/CFG/D96/scores.json          lambda grid per corrected configuration

The wrong-window fraction is a post-hoc, evaluator-only diagnostic computed with the
clean stems (reference_window_margins_db < 0); the separator never sees it.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from aar_pilot.report_lambda_real import contrasts, load  # noqa: E402

CONFIGS = {  # name: (run directory suffix, calibration s, safeguard)
    "REF": ("", 2.0, False),
    "S2": ("-S2", 2.0, True),
    "S1": ("-S1", 1.0, True),
    "S05": ("-S05", 0.5, True),
    "C05": ("-C05", 0.5, False),
}
DRIFT_SCENES = ("p094-p095_-060", "p094-p095_-120")
LAMBDAS = (1.0, 1.5, 2.0, 3.0, 4.0)


def identity_table(runs: Path) -> pd.DataFrame:
    rows = []
    for config, (suffix, calibration, safe) in CONFIGS.items():
        records = runs/f"validation-lowlat-64{suffix}"/"records"
        if not records.exists():
            continue
        for path in sorted(records.glob("*.json")):
            record = json.loads(path.read_text(encoding="utf-8"))
            aux = record["methods"]["AUXIVA"]
            identity = aux["identity"]
            guard = identity.get("safeguard", {})
            windows = np.asarray(aux["secondary"]["reference_window_margins_db"], dtype=float)
            valid = windows[np.isfinite(windows) & (windows != 0)]
            rechecks = guard.get("rechecks", [])
            rows.append(dict(
                config=config, calibration_s=calibration, safeguard=safe, case_id=record["case_id"],
                dyad_index=record["dyad_index"], separation_deg=record["separation_deg"],
                side=record["side"], status=identity["status"],
                decision_margin_dB=identity.get("margin_dB"),
                first_available_ms=aux["first_available_ms"], fallback_fraction=aux["fallback_fraction"],
                checks=guard.get("checks"), switches=len(guard.get("switches", [])),
                switch_samples=";".join(str(s["sample"]) for s in guard.get("switches", [])),
                ambiguous_checks=sum(r["proposed"] is None for r in rechecks),
                disagreeing_checks=sum(r["proposed"] is not None and r["proposed"] != r["current"]
                                       for r in rechecks),
                windows=len(valid), wrong_windows=int((valid < 0).sum()),
                wrong_fraction=float((valid < 0).mean()) if len(valid) else np.nan,
                global_margin_dB=aux["secondary"]["reference_assignment_margin_db"],
                window_margins_dB=";".join(f"{v:.1f}" for v in windows),
                B_AUXIVA=aux["B"], B_MASK=record["methods"]["MASK"]["B"],
                overruns=aux["overruns"], deadline_fallback_blocks=aux["active_deadline_fallback_blocks"]))
    return pd.DataFrame(rows)


def lambda_table(runs: Path) -> tuple[pd.DataFrame, dict]:
    frames, closures = [], {}
    for config in CONFIGS:
        diag = runs/"diagnostic-004" if config == "REF" else runs/"diagnostic-005"/config
        if not (diag/"D96"/"scores.json").exists():
            continue
        wide, closure = contrasts(load(diag, (96,)))
        wide = wide[wide["scale"].isin(LAMBDAS)].copy()
        wide.insert(0, "config", config)
        frames.append(wide)
        closures[config] = closure
    return pd.concat(frames, ignore_index=True), closures


def only_table(runs: Path) -> pd.DataFrame:
    rows = []
    for config in CONFIGS:
        diag = runs/"diagnostic-004" if config == "REF" else runs/"diagnostic-005"/config
        if not (diag/"D96"/"scores.json").exists():
            continue
        scores = load(diag, (96,))
        only = scores[~np.isfinite(scores["scale"]) & (scores["factor"] == 1.0)]
        for condition, cell in only.groupby("condition"):
            rows.append(dict(config=config, condition=condition, B_mean=cell["B"].mean(),
                             n_positive=int((cell["B"] > 0).sum()), n=len(cell)))
    return pd.DataFrame(rows)


def oracle_check(wide: pd.DataFrame) -> dict:
    """ORACLE0, ORACLE_D and UNPROC do not depend on the separator: they must equal REF."""
    keys, names = ["case_id", "scale"], ["ORACLE0", "ORACLE_D", "UNPROC"]
    ref = wide[wide["config"] == "REF"][keys + names]
    out = {}
    for config, cell in wide[wide["config"] != "REF"].groupby("config"):
        both = cell[keys + names].merge(ref, on=keys, suffixes=("", "_ref"), validate="1:1")
        out[config] = dict(rows=len(both), **{n: float((both[n] - both[f"{n}_ref"]).abs().max())
                                              for n in names})
    return out


def summary(wide: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (config, scale), cell in wide.groupby(["config", "scale"], sort=False):
        dyads = cell.groupby("dyad_index")["B_AUXIVA"].mean()
        rows.append(dict(config=config, scale=scale,
                         B_AUXIVA_mean=cell["B_AUXIVA"].mean(), B_AUXIVA_min=cell["B_AUXIVA"].min(),
                         n_positive_AUXIVA=int((cell["B_AUXIVA"] > 0).sum()), n=len(cell),
                         dyad_1=dyads.get(1), dyad_2=dyads.get(2), dyad_3=dyads.get(3),
                         L_gate=cell["L_gate"].mean(), L_est=cell["L_est_AUXIVA"].mean(),
                         L_res_AUXIVA=cell["L_res_AUXIVA"].mean(),
                         B_ORACLE_D_GATED=cell["B_ORACLE_D_GATED"].mean(),
                         B_MASK_mean=cell["B_MASK"].mean(),
                         n_positive_MASK=int((cell["B_MASK"] > 0).sum())))
    return pd.DataFrame(rows)


def hypotheses(identity: pd.DataFrame, table: pd.DataFrame) -> dict:
    get = identity.set_index(["config", "case_id"])
    out = {}
    if {"REF", "S2"} <= set(identity["config"]):
        drift = {case: dict(REF=float(get.loc[("REF", case), "wrong_fraction"]),
                            S2=float(get.loc[("S2", case), "wrong_fraction"]),
                            S2_switches=int(get.loc[("S2", case), "switches"]))
                 for case in DRIFT_SCENES}
        ref_clean = identity[(identity["config"] == "REF") & (identity["wrong_windows"] == 0)]["case_id"]
        spurious = [case for case in ref_clean if get.loc[("S2", case), "wrong_windows"] > 0]
        out["H5"] = dict(drift=drift, ref_clean_scenes=len(ref_clean), new_wrong_windows_in=spurious,
                         confirmed=bool(all(d["REF"] >= 0.5 and d["S2"] <= 0.25 for d in drift.values())
                                        and not spurious))
    gate = table[table["scale"] == 1.0].set_index("config")
    out["H6"] = dict(
        L_gate_lambda1={c: float(gate.loc[c, "L_gate"]) for c in gate.index},
        fallback_fraction={c: float(identity[identity["config"] == c]["fallback_fraction"].mean())
                           for c in identity["config"].unique()},
        wrong_windows_total={c: int(identity[identity["config"] == c]["wrong_windows"].sum())
                             for c in identity["config"].unique()},
        wrong_scenes={c: int((identity[identity["config"] == c]["wrong_windows"] > 0).sum())
                      for c in identity["config"].unique()})
    h7 = {}
    for config in ("S1", "S05"):
        cell = table[(table["config"] == config) & (table["scale"] >= 2)]
        if len(cell):
            h7[config] = {f"{s:g}": int(n) for s, n in zip(cell["scale"], cell["n_positive_AUXIVA"])}
    if h7:
        best = max(h7, key=lambda c: min(h7[c].values()))
        out["H7"] = dict(n_positive_lambda_ge_2=h7, best=best,
                         confirmed=bool(min(h7[best].values()) >= 10))
    return out


def figure(table: pd.DataFrame, identity: pd.DataFrame, output: Path) -> None:
    colors = dict(REF="#7f7f7f", S2="#1f77b4", S1="#2ca02c", S05="#d62728", C05="#ff7f0e")
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.8))
    ax = axes[0]
    for config, cell in table.groupby("config", sort=False):
        wide = dict(lw=6, alpha=0.45) if config == "REF" else {}
        ax.plot(cell["scale"], cell["B_AUXIVA_mean"], "o-", color=colors[config], label=f"AuxIVA {config}",
                **wide)
    ref = table[table["config"] == "REF"]
    ax.plot(ref["scale"], ref["B_MASK_mean"], "k--", label="Máscara (REF)")
    ax.axhline(0, color="k", lw=0.6)
    ax.set(xlabel="λ", ylabel="B médio (ΔMBSTOI)", title="Benefício, D = 96 (2,18 ms)")
    ax.legend(fontsize=7)
    ax = axes[1]
    for config, cell in table.groupby("config", sort=False):
        wide = dict(lw=6, alpha=0.45) if config == "REF" else {}
        ax.plot(cell["scale"], cell["n_positive_AUXIVA"], "o-", color=colors[config], label=config, **wide)
    ax.axhline(10, color="k", lw=0.6, ls=":")
    ax.set(xlabel="λ", ylabel="cenas com B > 0 (de 18)", title="AuxIVA: cenas positivas", ylim=(0, 18.5))
    ax = axes[2]
    order = list(CONFIGS)
    frac = identity.pivot(index="case_id", columns="config", values="wrong_fraction")
    frac = frac[[c for c in order if c in frac]]
    shown = frac[(frac > 0).any(axis=1)]
    x = np.arange(len(shown))
    width = 0.8 / max(1, len(shown.columns))
    for i, config in enumerate(shown.columns):
        ax.bar(x + i*width, shown[config], width, color=colors[config], label=config)
    ax.set_xticks(x + 0.4 - width/2, [c.replace("p0", "") for c in shown.index], rotation=45, ha="right",
                  fontsize=7)
    ax.set(ylabel="fração de janelas de 1 s erradas", title="Identidade (avaliador, pós-hoc)",
           ylim=(0, 1))
    ax.legend(fontsize=7)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(output/f"fig_safeguard_D96.{ext}", dpi=200)
    plt.close(fig)


def main(args: argparse.Namespace) -> None:
    runs, output = Path(args.runs), Path(args.output)
    (output/"tables").mkdir(parents=True, exist_ok=True)
    (output/"figures").mkdir(parents=True, exist_ok=True)
    identity = identity_table(runs)
    wide, closures = lambda_table(runs)
    table = summary(wide)
    identity.to_csv(output/"tables"/"identity_by_scene.csv", index=False)
    wide.to_csv(output/"tables"/"lambda_by_scene.csv", index=False)
    table.to_csv(output/"tables"/"summary_config_lambda.csv", index=False)
    only_table(runs).to_csv(output/"tables"/"only_reinforcement.csv", index=False)
    endpoints = wide.rename(columns=dict(case_id="scene_id", dyad_index="dyad", separation_deg="angle",
                                         delay_samples="D", scale="lambda"))
    endpoints = endpoints.assign(condition="AUXIVA_" + endpoints["config"], Q=endpoints["AUXIVA"],
                                 B=endpoints["B_AUXIVA"])
    endpoints[["scene_id", "dyad", "angle", "side", "D", "lambda", "condition", "Q", "UNPROC", "B"]].to_csv(
        output/"endpoints.csv", index=False)
    checks = dict(closure=closures, oracle_vs_REF=oracle_check(wide), hypotheses=hypotheses(identity, table))
    (output/"tables"/"checks_and_hypotheses.json").write_text(
        json.dumps(checks, indent=2, default=float), encoding="utf-8")
    figure(table, identity, output/"figures")
    pd.set_option("display.width", 200)
    print(table.round(4).to_string(index=False))
    print(identity.groupby("config", sort=False)[["switches", "wrong_windows", "fallback_fraction",
                                                   "B_AUXIVA"]].agg(["sum", "mean"]).round(3))
    print(json.dumps(checks, indent=1, default=float))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", default="runs")
    parser.add_argument("--output", default="runs/diagnostic-005")
    main(parser.parse_args())
