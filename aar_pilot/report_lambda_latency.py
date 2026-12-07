"""Cross-latency report for diagnostic-004: B(D, lambda) for D in {96, 192, 768}.

Inputs (all copied from the RTX, no audio):
  runs/diagnostic-004/D96/scores.json
  runs/diagnostic-003/D192/scores.json, runs/diagnostic-003/D768/scores.json
ORACLE0(lambda) is independent of D; it is taken from D96 and checked against
the D192 copy (identical scenes and sources).

Writes runs/diagnostic-004/endpoints.csv (machine-readable, no interpretation),
tables/ and figures/ (central figure: B versus latency and lambda).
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

ROOT = Path(__file__).resolve().parents[1]
MS = {96: 1000 * 96 / 44100, 192: 1000 * 192 / 44100, 768: 1000 * 768 / 44100}
SOURCES = {96: ROOT/"runs"/"diagnostic-004"/"D96", 192: ROOT/"runs"/"diagnostic-003"/"D192",
           768: ROOT/"runs"/"diagnostic-003"/"D768"}
PANELS = ("ORACLE_D", "MASK", "AUXIVA")
TITLES = {"ORACLE_D": "Oráculo atrasado", "MASK": "Máscara STFT", "AUXIVA": "AuxIVA online"}


def load() -> pd.DataFrame:
    frames = []
    for delay, folder in SOURCES.items():
        frame = pd.DataFrame(json.loads((folder/"scores.json").read_text(encoding="utf-8"))["rows"])
        frame["scale"] = pd.to_numeric(frame["scale"].astype(str), errors="raise")
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def oracle0_check(scores: pd.DataFrame) -> dict:
    o = scores[(scores["condition"] == "ORACLE0") & (scores["factor"] == 1.0)]
    pivot = o.pivot_table(index=["case_id", "scale"], columns="delay_samples", values="Q")
    if 96 not in pivot or 192 not in pivot:
        return dict(compared=0)
    diff = (pivot[96] - pivot[192]).abs()
    return dict(compared=int(diff.notna().sum()), max_abs_difference=float(diff.max()))


def endpoints(scores: pd.DataFrame) -> pd.DataFrame:
    main = scores[scores["factor"] == 1.0].copy()
    # ORACLE0 does not depend on D: keep one copy, labelled D=0.
    oracle0 = main[main["condition"] == "ORACLE0"]
    oracle0 = oracle0[oracle0["delay_samples"] == oracle0["delay_samples"].min()].copy()
    oracle0["delay_samples"] = 0
    rest = main[main["condition"] != "ORACLE0"]
    out = pd.concat([oracle0, rest], ignore_index=True)
    out = out.rename(columns={"case_id": "scene_id", "dyad_index": "dyad",
                              "separation_deg": "angle", "delay_samples": "D", "scale": "lambda"})
    out["lambda"] = out["lambda"].map(lambda v: "inf" if np.isinf(v) else v)
    cols = ["scene_id", "dyad", "angle", "side", "D", "lambda", "condition", "Q", "UNPROC", "B"]
    return out[cols].sort_values(["D", "condition", "scene_id", "lambda"],
                                 key=lambda s: s.astype(str)).reset_index(drop=True)


def surface(scores: pd.DataFrame) -> pd.DataFrame:
    main = scores[(scores["factor"] == 1.0) & (scores["condition"] != "ORACLE0")]
    rows = []
    for (delay, condition, scale), cell in main.groupby(["delay_samples", "condition", "scale"]):
        dyads = cell.groupby("dyad_index")["B"].mean()
        rows.append(dict(D=delay, delay_ms=MS[delay], condition=condition, scale=scale,
                         isolation_db=(np.inf if np.isinf(scale) else 20*np.log10(scale)),
                         B_mean=cell["B"].mean(), n_positive=int((cell["B"] > 0).sum()), n=len(cell),
                         dyad_1=dyads.get(1), dyad_2=dyads.get(2), dyad_3=dyads.get(3),
                         consistent_3_dyads=bool((dyads > 0).all())))
    return pd.DataFrame(rows)


def save(fig, folder: Path, stem: str) -> None:
    for suffix in ("png", "pdf"):
        fig.savefig(folder/f"{stem}.{suffix}", dpi=220, bbox_inches="tight")
    plt.close(fig)


def fig_heatmaps(table: pd.DataFrame, folder: Path) -> None:
    delays = sorted(table["D"].unique())
    scales = sorted(s for s in table["scale"].unique() if np.isfinite(s)) + [np.inf]
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.6), sharey=True)
    limit = 0.2
    for ax, condition in zip(axes, PANELS):
        grid = np.full((len(scales), len(delays)), np.nan)
        count = np.full_like(grid, np.nan)
        for _, row in table[table["condition"] == condition].iterrows():
            i, j = scales.index(row["scale"]), delays.index(row["D"])
            grid[i, j], count[i, j] = row["B_mean"], row["n_positive"]
        image = ax.imshow(grid, cmap="RdBu", vmin=-limit, vmax=limit, aspect="auto", origin="lower")
        for i in range(len(scales)):
            for j in range(len(delays)):
                if np.isfinite(grid[i, j]):
                    ax.text(j, i, f"{grid[i, j]:+.3f}\n{int(count[i, j])}/18".replace(".", ","),
                            ha="center", va="center", fontsize=7, color="white" if abs(grid[i, j]) > 0.12 else "black")
        ax.set_xticks(range(len(delays)))
        ax.set_xticklabels([f"{MS[d]:.2f} ms\n({d})".replace(".", ",") for d in delays])
        ax.set_title(TITLES[condition])
        ax.set_xlabel("latência de entrega D")
    labels = [("só reforço" if np.isinf(s) else f"{s:g}".replace(".", ",")) for s in scales]
    axes[0].set_yticks(range(len(scales)))
    axes[0].set_yticklabels(labels)
    axes[0].set_ylabel("λ (razão reforço/direto)")
    right = axes[-1].secondary_yaxis("right")
    right.set_yticks(range(len(scales)))
    right.set_yticklabels([("∞" if np.isinf(s) else f"{20*np.log10(s):+.1f}").replace(".", ",")
                           for s in scales])
    right.set_ylabel("isolamento equivalente do direto (dB)")
    fig.colorbar(image, ax=axes, orientation="horizontal", fraction=0.05, pad=0.2, aspect=50,
                 label="B = ΔMBSTOI vs. não processado (média, 18 cenas)")
    fig.suptitle("B(D, λ): oráculo e separadores reais (número = cenas com B > 0)", fontsize=10)
    save(fig, folder, "fig_central_B_latency_lambda")


def fig_lines(table: pd.DataFrame, folder: Path) -> None:
    scales = [0.5, 1.0, 2.0, 4.0, np.inf]
    colors = plt.cm.viridis(np.linspace(0.05, 0.9, len(scales)))
    fig, axes = plt.subplots(1, 3, figsize=(13, 4), sharey=True)
    for ax, condition in zip(axes, PANELS):
        for color, scale in zip(colors, scales):
            rows = table[(table["condition"] == condition) & (table["scale"] == scale)].sort_values("D")
            label = "só reforço" if np.isinf(scale) else f"λ={scale:g} ({20*np.log10(scale):+.0f} dB)"
            ax.plot(rows["delay_ms"], rows["B_mean"], marker="o", color=color, label=label.replace(".", ","))
        ax.axhline(0, color="black", lw=0.8)
        ax.set_xscale("log")
        ax.set_xticks([MS[d] for d in (96, 192, 768)])
        ax.set_xticklabels(["2,18", "4,35", "17,4"])
        ax.set_xlabel("latência D (ms, escala log)")
        ax.set_title(TITLES[condition])
        ax.grid(alpha=0.25)
    axes[0].set_ylabel("B médio (18 cenas)")
    axes[-1].legend(fontsize=7.5)
    save(fig, folder, "fig_B_vs_latency_by_lambda")


def main(args: argparse.Namespace) -> None:
    out = args.output
    (out/"tables").mkdir(parents=True, exist_ok=True)
    (out/"figures").mkdir(parents=True, exist_ok=True)
    scores = load()
    check = oracle0_check(scores)
    ends = endpoints(scores)
    ends.to_csv(out/"endpoints.csv", index=False)
    table = surface(scores)
    table.replace({np.inf: "inf"}).to_csv(out/"tables"/"surface_B_D_lambda.csv", index=False)
    (out/"tables"/"oracle0_cross_check.json").write_text(json.dumps(check, indent=2) + "\n",
                                                         encoding="utf-8")
    fig_heatmaps(table, out/"figures")
    fig_lines(table, out/"figures")
    pd.set_option("display.width", 200)
    print(check)
    print(table.round(3).to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT/"runs"/"diagnostic-004")
    main(parser.parse_args())
