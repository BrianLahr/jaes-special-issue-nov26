"""Tables and figures for diagnostic-003 (lambda x real separators).

Reads runs/diagnostic-003/D192/scores.json and D768/scores.json (copied from
the RTX), merges ORACLE0(lambda) from the D=192 job, computes the
pre-registered contrasts and closures, and writes tables/ and figures/.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

CONDITIONS = ("ORACLE_D", "ORACLE_D_GATED", "MASK", "AUXIVA")
COLORS = {"ORACLE0": "#555555", "ORACLE_D": "#1f4e79", "ORACLE_D_GATED": "#6a9bc3",
          "MASK": "#127774", "AUXIVA": "#ad4f1d"}
LABELS = {"ORACLE0": "Oráculo D=0", "ORACLE_D": "Oráculo atrasado",
          "ORACLE_D_GATED": "Oráculo atrasado c/ gate AuxIVA",
          "MASK": "Máscara STFT", "AUXIVA": "AuxIVA online"}
MS = {96: 2.177, 192: 4.354, 768: 17.415}
DELAYS = (192, 768)


def load(diag: Path, delays=None) -> pd.DataFrame:
    frames = []
    for delay in (delays or DELAYS):
        rows = json.loads((diag/f"D{delay}"/"scores.json").read_text(encoding="utf-8"))["rows"]
        frame = pd.DataFrame(rows)
        frame["scale"] = pd.to_numeric(frame["scale"].astype(str).replace("inf", "inf"), errors="raise")
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def contrasts(scores: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    main = scores[(scores["factor"] == 1.0) & np.isfinite(scores["scale"])]
    oracle0 = (main[main["condition"] == "ORACLE0"]
               .set_index(["case_id", "scale"])["Q"].rename("ORACLE0"))
    wide = (main[main["condition"].isin(CONDITIONS)]
            .pivot_table(index=["delay_samples", "case_id", "dyad_index", "separation_deg", "side",
                                "UNPROC", "scale"], columns="condition", values="Q")
            .reset_index())
    wide = wide.join(oracle0, on=["case_id", "scale"])
    wide["L_delay"] = wide["ORACLE0"] - wide["ORACLE_D"]
    wide["L_gate"] = wide["ORACLE_D"] - wide["ORACLE_D_GATED"]
    wide["L_est_AUXIVA"] = wide["ORACLE_D_GATED"] - wide["AUXIVA"]
    for method in ("MASK", "AUXIVA"):
        wide[f"B_{method}"] = wide[method] - wide["UNPROC"]
        wide[f"L_res_{method}"] = wide["ORACLE_D"] - wide[method]
    for name in ("ORACLE0", "ORACLE_D", "ORACLE_D_GATED"):
        wide[f"B_{name}"] = wide[name] - wide["UNPROC"]
    closure = dict(
        total_max_abs=float(max(
            (wide["ORACLE0"] - wide["UNPROC"]
             - (wide[f"B_{m}"] + wide["L_delay"] + wide[f"L_res_{m}"])).abs().max()
            for m in ("MASK", "AUXIVA"))),
        gate_max_abs=float((wide["L_res_AUXIVA"] - wide["L_gate"] - wide["L_est_AUXIVA"]).abs().max()))
    return wide, closure


def summaries(wide: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (delay, scale), cell in wide.groupby(["delay_samples", "scale"]):
        for name in ("ORACLE0", "ORACLE_D", "ORACLE_D_GATED", "MASK", "AUXIVA"):
            b = cell[f"B_{name}"]
            dyads = cell.groupby("dyad_index")[f"B_{name}"].mean()
            angles = cell.groupby("separation_deg")[f"B_{name}"].mean()
            rows.append(dict(delay_samples=delay, delay_ms=MS[delay], scale=scale, condition=name,
                             B_mean=b.mean(), B_min=b.min(), B_max=b.max(),
                             n_positive=int((b > 0).sum()), n=len(b),
                             dyad_1=dyads.get(1), dyad_2=dyads.get(2), dyad_3=dyads.get(3),
                             consistent_3_dyads=bool((dyads > 0).all()),
                             deg_20=angles.get(20), deg_60=angles.get(60), deg_120=angles.get(120)))
    return pd.DataFrame(rows)


def decomposition(wide: pd.DataFrame) -> pd.DataFrame:
    cols = ["L_delay", "L_gate", "L_est_AUXIVA", "L_res_AUXIVA", "L_res_MASK",
            "B_AUXIVA", "B_MASK", "B_ORACLE_D"]
    out = wide.groupby(["delay_samples", "scale"])[cols].mean().reset_index()
    out["gate_share_of_L_res_AUXIVA"] = out["L_gate"] / out["L_res_AUXIVA"]
    return out


def only_table(scores: pd.DataFrame) -> pd.DataFrame:
    only = scores[np.isinf(scores["scale"]) & (scores["factor"] == 1.0)].copy()
    only["B"] = only["Q"] - only["UNPROC"]
    return (only.groupby(["delay_samples", "condition"])
            .agg(B_mean=("B", "mean"), B_min=("B", "min"), B_max=("B", "max"),
                 n_positive=("B", lambda s: int((s > 0).sum())), n=("B", "size"))
            .reset_index())


def level_table(scores: pd.DataFrame) -> pd.DataFrame:
    level = scores[scores["factor"] != 1.0]
    base = scores[(scores["factor"] == 1.0) & (scores["condition"] == "AUXIVA")
                  & (scores["scale"] == 2.0) & (scores["delay_samples"] == min(scores["delay_samples"]))]
    base = base.set_index("case_id")["Q"]
    out = level[["case_id", "factor", "Q"]].copy()
    out["Q_factor_1"] = out["case_id"].map(base)
    out["delta"] = out["Q"] - out["Q_factor_1"]
    return out


def save(fig, output: Path, stem: str) -> None:
    for suffix in ("png", "pdf"):
        fig.savefig(output/f"{stem}.{suffix}", dpi=220, bbox_inches="tight")
    plt.close(fig)


def fig_benefit(summary: pd.DataFrame, only: pd.DataFrame, wide: pd.DataFrame, output: Path) -> None:
    fig, axes = plt.subplots(1, len(DELAYS), figsize=(5.5*len(DELAYS), 4.2), sharey=True, squeeze=False)
    axes = axes[0]
    for ax, delay in zip(np.atleast_1d(axes), DELAYS):
        cell = summary[summary["delay_samples"] == delay]
        for name in ("ORACLE0", "ORACLE_D", "ORACLE_D_GATED", "MASK", "AUXIVA"):
            rows = cell[cell["condition"] == name].sort_values("scale")
            ax.plot(rows["scale"], rows["B_mean"], marker="o", color=COLORS[name],
                    label=LABELS[name], lw=2 if name in ("MASK", "AUXIVA") else 1.3,
                    ls="--" if name == "ORACLE0" else "-")
            if name in ("MASK", "AUXIVA"):
                per_dyad = (wide[wide["delay_samples"] == delay]
                            .groupby(["dyad_index", "scale"])[f"B_{name}"].mean().reset_index())
                for _, d in per_dyad.groupby("dyad_index"):
                    ax.plot(d["scale"], d[f"B_{name}"], color=COLORS[name], lw=0.6, alpha=0.35)
            match = only[(only["delay_samples"] == delay) & (only["condition"] == name)]
            if len(match):
                ax.scatter([5.0], match["B_mean"], color=COLORS[name], marker="D", zorder=3)
        ax.axhline(0, color="black", lw=0.8)
        ax.set_xticks([0.5, 1, 1.5, 2, 3, 4, 5.0])
        ax.set_xticklabels(["0,5", "1", "1,5", "2", "3", "4", "só\nreforço"])
        ax.set_xlabel("λ (escala do reforço)")
        ax.set_title(f"D = {delay} amostras ({MS[delay]:.3f} ms)".replace(".", ","))
        ax.grid(alpha=0.25)
    axes[0].set_ylabel("B = ΔMBSTOI vs. não processado (média de 18 cenas)")
    axes[-1].legend(fontsize=7.5, loc="lower left")
    fig.suptitle("Benefício em função de λ: oráculo × separadores reais (linhas finas = díades)",
                 fontsize=10)
    save(fig, output, "fig1_B_vs_lambda")


def fig_decomposition(decomp: pd.DataFrame, output: Path) -> None:
    fig, axes = plt.subplots(1, len(DELAYS), figsize=(5.5*len(DELAYS), 4), sharey=True, squeeze=False)
    axes = axes[0]
    for ax, delay in zip(np.atleast_1d(axes), DELAYS):
        rows = decomp[decomp["delay_samples"] == delay].sort_values("scale")
        for column, color, label in (("L_delay", "#1f4e79", "L_delay (atraso, oráculo)"),
                                     ("L_gate", "#6a9bc3", "L_gate (calibração sem reforço)"),
                                     ("L_est_AUXIVA", "#ad4f1d", "L_est (erro de estimação AuxIVA)"),
                                     ("B_AUXIVA", "black", "B AuxIVA")):
            ax.plot(rows["scale"], rows[column], marker="o", color=color, label=label)
        ax.axhline(0, color="black", lw=0.8)
        ax.set_xlabel("λ")
        ax.set_title(f"Decomposição AuxIVA, D = {delay}")
        ax.grid(alpha=0.25)
    axes[0].set_ylabel("ΔMBSTOI (média de 18 cenas)")
    axes[0].legend(fontsize=8)
    fig.suptitle("ORACLE0(λ) − UNPROC = B + L_delay + L_gate + L_est", fontsize=10)
    save(fig, output, "fig2_decomposition_auxiva")


def fig_angles(summary: pd.DataFrame, output: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    styles = {20: "-", 60: "--", 120: ":"}
    for ax, method in zip(axes, ("AUXIVA", "MASK")):
        cell = summary[(summary["delay_samples"] == min(DELAYS)) & (summary["condition"] == method)]
        cell = cell.sort_values("scale")
        for degree in (20, 60, 120):
            ax.plot(cell["scale"], cell[f"deg_{degree}"], ls=styles[degree], marker="o",
                    color=COLORS[method], label=f"{degree}°")
        ax.axhline(0, color="black", lw=0.8)
        ax.set_title(f"{LABELS[method]}, D = {min(DELAYS)}")
        ax.set_xlabel("λ")
        ax.grid(alpha=0.25)
        ax.legend(fontsize=8)
    axes[0].set_ylabel("B médio por ângulo (6 cenas)")
    save(fig, output, f"fig3_B_by_angle_d{min(DELAYS)}")


def main(args: argparse.Namespace) -> None:
    diag = args.diag
    global DELAYS
    DELAYS = tuple(args.delays)
    scores = load(diag)
    wide, closure = contrasts(scores)
    summary = summaries(wide)
    decomp = decomposition(wide)
    only = only_table(scores)
    level = level_table(scores)
    tables = diag/"tables"
    figures = diag/"figures"
    tables.mkdir(exist_ok=True)
    figures.mkdir(exist_ok=True)
    scores.replace({np.inf: "inf"}).to_csv(tables/"scores_long.csv", index=False)
    wide.to_csv(tables/"contrasts_by_case.csv", index=False)
    summary.to_csv(tables/"summary_by_lambda.csv", index=False)
    decomp.to_csv(tables/"decomposition.csv", index=False)
    only.to_csv(tables/"reinforcement_only.csv", index=False)
    level.to_csv(tables/"level_control.csv", index=False)
    (tables/"closure.json").write_text(json.dumps(closure, indent=2) + "\n", encoding="utf-8")
    fig_benefit(summary, only, wide, figures)
    fig_decomposition(decomp, figures)
    fig_angles(summary, figures)
    pd.set_option("display.width", 220, "display.max_columns", 30)
    print(summary.round(3).to_string(index=False))
    print(decomp.round(3).to_string(index=False))
    print(only.round(3).to_string(index=False))
    print(level.to_string(index=False))
    print(closure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delays", type=int, nargs="+", default=[192, 768])
    parser.add_argument("--diag", type=Path, default=Path(__file__).resolve().parents[1]/"runs"/"diagnostic-003")
    main(parser.parse_args())
