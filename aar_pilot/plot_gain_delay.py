"""Plot the diagnostic-002 gain x delay tables (heatmaps, curves, alignment)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import TwoSlopeNorm, Normalize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aar_pilot.diagnostics import comb_response  # noqa: E402

DYAD_COLORS = {1: "#1f4e79", 2: "#c07a00", 3: "#6a3d9a"}
DYAD_MARKERS = {1: "o", 2: "s", 3: "^"}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save(fig, output: Path, stem: str) -> None:
    for suffix in ("png", "pdf"):
        fig.savefig(output / f"{stem}.{suffix}", dpi=220, bbox_inches="tight")


def delay_layout(summary: pd.DataFrame):
    delays = sorted(summary["effective_ms"].unique())
    scales = sorted(summary["scale"].unique())
    return delays, scales


def pivot(summary: pd.DataFrame, column: str) -> np.ndarray:
    delays, scales = delay_layout(summary)
    table = np.full((len(scales), len(delays)), np.nan)
    for _, row in summary.iterrows():
        i = scales.index(row["scale"])
        j = delays.index(row["effective_ms"])
        table[i, j] = row[column]
    return table


def annotate(ax, table, fmt="{:.3f}", fontsize=7):
    for i in range(table.shape[0]):
        for j in range(table.shape[1]):
            value = table[i, j]
            if np.isfinite(value):
                ax.text(j, i, fmt.format(value), ha="center", va="center",
                        fontsize=fontsize, color="black")


def fig_heatmap(summary: pd.DataFrame, output: Path) -> None:
    delays, scales = delay_layout(summary)
    table = pivot(summary, "benefit_mean")
    limit = float(np.nanmax(np.abs(table)))
    norm = TwoSlopeNorm(vmin=-limit, vcenter=0.0, vmax=limit)
    fig, ax = plt.subplots(figsize=(8.0, 4.4), layout="constrained")
    mesh = ax.imshow(table, aspect="auto", cmap="RdYlGn", norm=norm,
                     origin="lower")
    ax.set_xticks(range(len(delays)),
                  [f"{value:.3f}".replace(".", ",") for value in delays])
    ax.set_yticks(range(len(scales)),
                  [f"{value:g}".replace(".", ",") for value in scales])
    ax.set(xlabel="Atraso efetivo (ms)", ylabel="λ (escala do reforço)",
           title="ΔMBSTOI médio vs UNPROC — 6 cenas de 60°")
    annotate(ax, table)
    fig.colorbar(mesh, ax=ax, label="ΔMBSTOI")
    save(fig, output, "fig1_heatmap")
    plt.close(fig)


def fig_curves(grid: pd.DataFrame, output: Path) -> None:
    scales = sorted(grid["scale"].unique())
    panels = scales
    fig, axes = plt.subplots(2, 3, figsize=(12.0, 6.4), layout="constrained",
                             sharex=True, sharey=True)
    axes = axes.ravel()
    for ax, scale in zip(axes, panels):
        subset = grid[np.isclose(grid["scale"], scale)]
        for dyad in sorted(subset["dyad_index"].unique()):
            rows = subset[subset["dyad_index"] == dyad]
            means = rows.groupby("effective_ms")["benefit_vs_unproc"].mean()
            ax.plot(means.index, means.values, color=DYAD_COLORS[dyad],
                    marker=DYAD_MARKERS[dyad], lw=1.6, ms=4.5,
                    label=f"Díade {dyad}")
        ax.axhline(0, color=".25", lw=0.9, ls="--")
        ax.set_title(f"λ = {scale:g}".replace(".", ","), fontsize=10)
        ax.grid(alpha=0.2)
    for ax in axes[len(panels):]:
        ax.axis("off")
    axes[0].set_ylabel("ΔMBSTOI vs UNPROC")
    for ax in axes[-3:]:
        ax.set_xlabel("Atraso efetivo (ms)")
    axes[0].legend(frameon=False, fontsize=8)
    fig.suptitle("Benefício por díade e intensidade de reforço", fontsize=12)
    save(fig, output, "fig2_curves")
    plt.close(fig)


def fig_fraction(summary: pd.DataFrame, output: Path) -> None:
    delays, scales = delay_layout(summary)
    table = pivot(summary, "fraction_positive")
    fig, ax = plt.subplots(figsize=(8.0, 4.4), layout="constrained")
    mesh = ax.imshow(table, aspect="auto", cmap="Blues", origin="lower",
                     norm=Normalize(vmin=0.0, vmax=1.0))
    ax.set_xticks(range(len(delays)),
                  [f"{value:.3f}".replace(".", ",") for value in delays])
    ax.set_yticks(range(len(scales)),
                  [f"{value:g}".replace(".", ",") for value in scales])
    ax.set(xlabel="Atraso efetivo (ms)", ylabel="λ (escala do reforço)",
           title="Fração de cenas com ΔMBSTOI > 0 (6 cenas)")
    annotate(ax, table, fmt="{:.2f}")
    fig.colorbar(mesh, ax=ax, label="fração positiva")
    save(fig, output, "fig3_fraction_positive")
    plt.close(fig)


def fig_alignment(alignment: pd.DataFrame, output: Path) -> None:
    cases = sorted(alignment["case_id"].unique())
    fig, axes = plt.subplots(1, len(cases), figsize=(12.5, 4.0),
                             layout="constrained", sharey=True)
    if len(cases) == 1:
        axes = [axes]
    for ax, case_id in zip(axes, cases):
        rows = alignment[alignment["case_id"] == case_id].sort_values("lag_samples")
        official = rows["official_Q"].iloc[0]
        ax.plot(rows["lag_samples"], rows["Q_ref_shift"], color="#ad4f1d",
                marker="o", ms=4, lw=1.7, label="referência deslocada")
        ax.plot(rows["lag_samples"], rows["Q_both_shift"], color="#127774",
                marker="s", ms=4, lw=1.7, ls="--", label="referência+saída deslocadas")
        ax.axhline(official, color=".25", lw=1.0, ls=":", label="oficial (sem shift)")
        ax.set_title(case_id, fontsize=9)
        ax.set_xlabel("Deslocamento global k (amostras)")
        ax.grid(alpha=0.2)
    axes[0].set_ylabel("MBSTOI")
    axes[0].legend(frameon=False, fontsize=7)
    fig.suptitle("Sensibilidade ao alinhamento global (λ=1, D=768) — diagnóstico", fontsize=12)
    save(fig, output, "fig4_alignment")
    plt.close(fig)


def fig_spectral(manifest: dict, output: Path) -> None:
    gain_a = 3.1622776601683795
    rate = manifest["sample_rate_hz"]
    delays = manifest["nominal_delays_samples"]
    scales = manifest["scales"]
    frequencies = np.linspace(1.0, 8000.0, 4000)
    fig, axes = plt.subplots(1, 2, figsize=(12.0, 4.4), layout="constrained")

    ax = axes[0]
    delay = delays["17.415"]
    colors = plt.cm.viridis(np.linspace(0.05, 0.95, len(scales)))
    for scale, color in zip(scales, colors):
        response = comb_response(frequencies, rate, delay, gain_a * scale)
        ax.plot(frequencies / 1000.0, 20.0 * np.log10(np.abs(response) + 1e-12),
                color=color, lw=1.3, label=f"λ = {scale:g}")
    ax.axhline(0.0, color=".3", lw=0.8, ls="--")
    ax.set(xlabel="Frequência (kHz)", ylabel="|1 + λ(g_A−1)e^{−jωD}| (dB)",
           title=f"Filtro equivalente do alvo · D = {delay} amostras (17,415 ms)")
    ax.grid(alpha=0.2)
    ax.legend(frameon=False, fontsize=7, ncol=2)

    ax = axes[1]
    for nominal, delay in delays.items():
        minima = []
        for scale in scales:
            response = comb_response(frequencies, rate, delay, gain_a * scale)
            minima.append(float(np.min(np.abs(response))))
        ax.plot(scales, minima, marker="o", ms=4, lw=1.4,
                label=f"D = {delay}")
    ax.axhline(1.0, color=".25", lw=0.9, ls="--", label="amplitude do direto")
    ax.set(xlabel="λ (escala do reforço)", ylabel="mín_f |H(f)|",
           title="Magnitude mínima do filtro do alvo")
    ax.grid(alpha=0.2)
    ax.legend(frameon=False, fontsize=7, ncol=2)
    save(fig, output, "fig5_spectral")
    plt.close(fig)


def fig_levels(summary: pd.DataFrame, output: Path) -> None:
    delays, scales = delay_layout(summary)
    table = pivot(summary, "max_peak")
    fig, ax = plt.subplots(figsize=(8.0, 4.4), layout="constrained")
    mesh = ax.imshow(20.0 * np.log10(table + 1e-12), aspect="auto",
                     cmap="magma", origin="lower")
    ax.set_xticks(range(len(delays)),
                  [f"{value:.3f}".replace(".", ",") for value in delays])
    ax.set_yticks(range(len(scales)),
                  [f"{value:g}".replace(".", ",") for value in scales])
    ax.set(xlabel="Atraso efetivo (ms)", ylabel="λ (escala do reforço)",
           title="Pico máximo por condição (dBFS) — risco de clipping")
    annotate(ax, 20.0 * np.log10(table + 1e-12), fmt="{:.1f}", fontsize=6.5)
    fig.colorbar(mesh, ax=ax, label="pico (dBFS)")
    save(fig, output, "fig6_levels")
    plt.close(fig)


def main(args: argparse.Namespace) -> None:
    diag = args.diag.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest = read_json(diag / "manifest.json")
    grid = pd.read_csv(diag / "tables" / "grid.csv")
    summary = pd.read_csv(diag / "tables" / "grid_summary.csv")
    alignment = pd.read_csv(diag / "tables" / "alignment.csv")

    fig_heatmap(summary, output)
    fig_curves(grid, output)
    fig_fraction(summary, output)
    fig_alignment(alignment, output)
    fig_spectral(manifest, output)
    fig_levels(summary, output)
    print(f"figures written to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diag", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args)
