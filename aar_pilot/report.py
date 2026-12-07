"""Build pilot tables and vector/raster figures from archived case records."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

METHODS = ("MASK", "AUXIVA")
ANGLES = (20, 60, 120)
COLORS = {"MASK": "#127774", "AUXIVA": "#ad4f1d"}
LABELS = {"MASK": "Máscara STFT", "AUXIVA": "AuxIVA online"}
KEYS = ("B", "L_delay", "L_residual")


def case_rows(run: Path, dyads: int) -> tuple[pd.DataFrame, list[dict]]:
    manifest = json.loads((run/"manifest.json").read_text(encoding="utf-8"))
    rows, missing = [], []
    for case in manifest["cases"]:
        if case["dyad_index"] > dyads:
            continue
        case_id = case["case_id"]
        path = run/"records"/f"{case_id}.json"
        if not path.is_file():
            missing.append(dict(case_id=case_id, reason="missing case record"))
            continue
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["status"] != "valid":
            missing.append(dict(case_id=case_id, reason=record["error"]))
            continue
        for method in METHODS:
            info = record["methods"][method]
            secondary = info["secondary"] or {}
            matched = info["matched_secondary"] or {}
            rows.append(dict(
                case_id=case_id, dyad=case["dyad_index"], degrees=case["separation_deg"],
                side=case["side"], method=method, **{k: info[k] for k in KEYS},
                MBSTOI_UNPROC=record["scores"]["UNPROC"], MBSTOI_ORACLE0=record["scores"]["ORACLE0"],
                MBSTOI_ORACLE_D=record["scores"][f"ORACLE_D_{info['delay_samples']}"],
                MBSTOI_PROC=record["scores"][method], identity_available=info["identity_available"],
                identity_correct=secondary.get("reference_assignment_correct"),
                identity_status=info["identity"]["status"],
                swaps_suspected=secondary.get("reference_window_sign_changes"),
                first_available_ms=info["first_available_ms"],
                fallback_pct=100*info["fallback_fraction"], overruns=info["overruns"],
                block_count=info["block_count"], rejected_updates=info["rejected_updates"],
                **{f"block_{k}_ms": v for k, v in info["block_ms"].items()},
                **{f"matched_delta_si_sdr_{ear}_db": matched.get(f"delta_si_sdr_{ear}_db")
                   for ear in ("L", "R")},
                **{k: secondary.get(k) for k in (
                    "si_sdr_L_db", "si_sdr_R_db", "delta_si_sdr_L_db", "delta_si_sdr_R_db",
                    "separator_a_target_retention_db", "separator_a_leakage_ratio_db",
                    "ild_rmse_db", "ipd_rmse_deg")}))
    return pd.DataFrame(rows), missing


def save(fig, output: Path, stem: str) -> None:
    for ext in ("png", "pdf"):
        fig.savefig(output/f"{stem}.{ext}", dpi=320)
    plt.close(fig)


def by_angle(frame: pd.DataFrame, output: Path, n: int) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.7), layout="constrained", sharey=True)
    titles = ("B · benefício efetivo", "Lᵈ · efeito do atraso", "Lʳ · diferença residual")
    for ax, key, title in zip(axes, KEYS, titles):
        for method, offset in zip(METHODS, (-3, 3)):
            chunk = frame[frame.method == method]
            for angle, group in chunk.groupby("degrees"):
                jitter = np.linspace(-1.6, 1.6, len(group)) if len(group) > 1 else 0
                ax.scatter(angle+offset+jitter, group[key], color=COLORS[method], alpha=.65, s=23)
            mean = chunk.groupby("degrees")[key].mean()
            ax.plot(mean.index+offset, mean, marker="D", ms=5, lw=1, color=COLORS[method],
                    label=LABELS[method])
        ax.set(title=title, xlabel="Separação angular (°)", xticks=ANGLES)
        ax.axhline(0, color=".35", lw=.75)
        ax.grid(axis="y", alpha=.2)
    axes[0].set_ylabel("Diferença de MBSTOI")
    axes[-1].legend(loc="best", fontsize=8)
    fig.suptitle(f"AAR com caminho direto sem atraso · {n} cenas válidas por método")
    save(fig, output, "fig1_contrastes")


def identity(rows: pd.DataFrame, output: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(8.3, 6.2), layout="constrained")
    a, b, c, d = axes.flat
    for method, offset in zip(METHODS, (-3.5, 3.5)):
        color = COLORS[method]
        label = LABELS[method]
        for angle, group in rows[rows.method == method].groupby("degrees"):
            x = angle+offset
            n = len(group)
            covered = int(group.identity_available.sum())
            correct = int(group.identity_correct.eq(True).sum())
            for ax, count in ((a, covered), (b, correct)):
                ax.bar(x, count/n*100, width=6, color=color, alpha=.7,
                       label=label if angle == ANGLES[0] else None)
                ax.text(x, count/n*100+2, f"{count}/{n}", ha="center", fontsize=7)
            values = pd.to_numeric(group.first_available_ms, errors="coerce").dropna()/1000
            c.scatter([x]*len(values), values, color=color, s=18, alpha=.55)
            if covered < n:
                c.scatter(x, 2.48, marker="x", color=color, s=40)
                c.annotate(f"{n-covered}/{n}", (x, 2.48), xytext=(7, 0),
                           textcoords="offset points", fontsize=7)
            d.scatter([x]*n, group.fallback_pct, alpha=.45, s=19, color=color)
            d.scatter(x, group.fallback_pct.mean(), marker="D", s=34, color=color)
    for ax in axes.flat:
        ax.set(xticks=ANGLES, xlabel="Separação angular (°)")
        ax.grid(axis="y", alpha=.17)
    a.set(title="Identidade disponível", ylabel="% de cenas", ylim=(0, 116))
    b.set(title="Identidade correta (auditoria pós-hoc)", ylabel="% de cenas", ylim=(0, 116))
    c.set(title="Primeiro reforço identificável", ylabel="Tempo (s)", ylim=(-.15, 2.7),
          yticks=(0, 1, 2, 2.48), yticklabels=("0", "1", "2", "Nunca"))
    d.set(title="Tempo em caminho direto (fallback)", ylabel="% do intervalo", ylim=(-6, 108))
    a.legend(fontsize=8, loc="lower right")
    fig.suptitle("Identidade A/B e disponibilidade do reforço")
    save(fig, output, "fig2_identidade")


def scatter(rows: pd.DataFrame, output: Path) -> None:
    rows = rows.assign(delta_scene=rows[
        ["matched_delta_si_sdr_L_db", "matched_delta_si_sdr_R_db"]].mean(axis=1, skipna=False))
    ids = rows.dropna(subset="delta_scene").groupby("case_id").size()
    matched = rows[rows.case_id.isin(ids[ids == 2].index)]
    fig, ax = plt.subplots(figsize=(7.3, 4.5), layout="constrained")
    for _, pair in matched.groupby("case_id"):
        ax.plot(pair.delta_scene, pair.B, color=".65", alpha=.45, lw=.8, zorder=1)
    markers = dict(zip(ANGLES, ("o", "s", "^")))
    for (method, degrees), group in matched.groupby(["method", "degrees"]):
        ax.scatter(group.delta_scene, group.B, s=36, color=COLORS[method], marker=markers[degrees],
                   label=f"{LABELS[method]} · {degrees}°")
    ax.axhline(0, lw=.75, color=".3")
    ax.axvline(0, lw=.75, color=".3")
    ax.set(xlabel="ΔSI-SDR da fonte A (dB, média L/R; intervalo ativo comum)",
           ylabel="B: MBSTOI(PROC) − MBSTOI(UNPROC)",
           title=f"Separação × utilidade AAR · {len(matched)//2}/{len(rows)//2} cenas pareáveis")
    if not matched.empty:
        ax.legend(fontsize=7, ncols=2)
    save(fig, output, "fig3_separacao_e_aar")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--dyads", type=int, choices=(1, 2, 3), required=True)
    args = parser.parse_args()
    rows, missing = case_rows(args.run, args.dyads)
    if rows.empty:
        raise ValueError("no complete paired case to report")
    sizes = (rows.groupby(["method", "degrees", "dyad"]).size()
             .rename("paired_sides").reset_index())
    dyads = (rows.groupby(["method", "degrees", "dyad"], as_index=False)[list(KEYS)]
             .mean().merge(sizes, on=["method", "degrees", "dyad"]))
    means = dyads.groupby(["method", "degrees"], as_index=False)[list(KEYS)].mean()
    correct = rows[rows.identity_correct.eq(True)].groupby("case_id").size()
    conditional = rows[rows.case_id.isin(correct[correct == 2].index)]
    count = len(rows)//2
    output = args.run
    rows.to_csv(output/"contrastes.csv", index=False)
    dyads.to_csv(output/"resumo_diades.csv", index=False)
    means.to_csv(output/"resumo_separacoes.csv", index=False)
    conditional.to_csv(output/"condicional_identidade_correta.csv", index=False)
    (output/"completude.json").write_text(json.dumps(dict(planned=args.dyads*6, valid=count,
        missing=missing, conditional_cases=len(conditional)//2), indent=2)+"\n", encoding="utf-8")
    by_angle(dyads, output, count)
    identity(rows, output)
    scatter(rows, output)


if __name__ == "__main__":
    main()
