"""Plot the diagnostic extension from archived CSV/JSON tables."""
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aar_pilot.diagnostics import comb_response

COLORS = {"MASK": "#127774", "AUXIVA": "#ad4f1d"}
LABELS = {"MASK": "Máscara STFT", "AUXIVA": "AuxIVA online"}
DYAD_COLORS = {1: "#1f4e79", 2: "#c07a00", 3: "#6a3d9a"}
DYAD_MARKERS = {1: "o", 2: "s", 3: "^"}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save(fig, output: Path, stem: str) -> None:
    for suffix in ("png", "pdf"):
        fig.savefig(output / f"{stem}.{suffix}", dpi=220, bbox_inches="tight")


def figure_delay(diag: Path, manifest: dict, output: Path, degrees: int = 60) -> None:
    sweep = pd.read_csv(diag / "tables" / "sweep.csv")
    sweep = sweep[sweep["separation_deg"] == degrees].copy()
    if sweep.empty:
        raise ValueError("no sweep rows for the requested separation")
    fig, ax = plt.subplots(figsize=(7.2, 4.4), layout="constrained")
    for dyad in sorted(sweep["dyad_index"].unique()):
        rows = sweep[sweep["dyad_index"] == dyad]
        ax.scatter(rows["effective_ms"], rows["benefit_vs_unproc"], s=22,
                   color=DYAD_COLORS[dyad], marker=DYAD_MARKERS[dyad],
                   alpha=0.35, linewidths=0)
        means = rows.groupby("effective_ms")["benefit_vs_unproc"].mean()
        ax.plot(means.index, means.values, color=DYAD_COLORS[dyad],
                marker=DYAD_MARKERS[dyad], lw=1.8, ms=5,
                label=f"Díade {dyad}")
    ax.axhline(0, color=".25", lw=0.9, ls="--")
    for value, label in ((11.61, "512 amostras"), (17.415, "768 amostras")):
        ax.axvline(value, color=".55", lw=0.7, ls=":")
        ax.text(value, ax.get_ylim()[0], label, rotation=90, va="bottom",
                ha="right", fontsize=7, color=".35")
    ax.set(xlabel="Atraso efetivo da estimativa (ms)",
           ylabel="Benefício do oráculo (MBSTOI − UNPROC)",
           title=f"Oráculo com caminho direto sem atraso · {degrees}° · 3 díades")
    ax.grid(alpha=0.2)
    ax.legend(frameon=False, fontsize=8)
    save(fig, output, "fig1_oracle_delay")
    plt.close(fig)


def figure_gated(diag: Path, run: Path, output: Path) -> None:
    gated = pd.read_csv(diag / "tables" / "gated.csv")
    unproc = []
    for path in sorted((run / "records").glob("*.json")):
        record = read_json(path)
        if record.get("status") == "valid":
            unproc.append(record["scores"]["UNPROC"])
    unproc_mean = float(np.mean(unproc))
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.4), layout="constrained")
    positions = [0, 1, 2]
    tick_labels = ["ORACLE-D", "ORACLE-D-GATED", "PROC"]
    for ax, method in zip(axes, ("MASK", "AUXIVA")):
        rows = gated[gated["method"] == method].sort_values("case_id")
        values = rows[["Q_oracle_d", "Q_gated", "Q_proc"]].to_numpy()
        for row in values:
            ax.plot(positions, row, color=".55", lw=0.55, alpha=0.35)
        mean = values.mean(axis=0)
        ax.plot(positions, mean, color=COLORS[method], marker="o", lw=2.4, ms=7,
                label="média das 18 cenas")
        ax.axhline(unproc_mean, color=".2", lw=1.0, ls="--",
                   label=f"UNPROC médio = {unproc_mean:.3f}")
        ax.set_xticks(positions, tick_labels)
        ax.set_ylabel("MBSTOI")
        ax.set_title(LABELS[method])
        ax.grid(axis="y", alpha=0.2)
        text = (f"L_gate = {rows['L_gate'].mean():+.3f}\n"
                f"L_est = {rows['L_est'].mean():+.3f}\n"
                f"L_residual = {rows['L_residual'].mean():+.3f}")
        ax.text(0.02, 0.98, text, transform=ax.transAxes, va="top", fontsize=8,
                bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=".7", alpha=0.9))
        ax.legend(frameon=False, fontsize=7, loc="lower left")
    save(fig, output, "fig2_gated")
    plt.close(fig)


def figure_spectral(diag: Path, manifest: dict, output: Path) -> None:
    gains = next(iter({tuple(case["gains"]) for case in manifest["cases"]}))
    gain_a = float(gains[0])
    ltas = pd.read_csv(diag / "tables" / "spectral_ltas.csv")
    echo = pd.read_csv(diag / "tables" / "target_echo_sweep.csv")

    fig, axes = plt.subplots(1, 3, figsize=(13.2, 4.2), layout="constrained")
    ax = axes[0]
    frequencies = np.linspace(20.0, 4000.0, 4000)
    for delay, color, label in ((768, "#ad4f1d", "768 amostras (17,4 ms)"),
                                (512, "#127774", "512 amostras (11,6 ms)")):
        response = comb_response(frequencies, 44100, delay, gain_a)
        ax.plot(frequencies / 1000.0, 20.0 * np.log10(np.abs(response) + 1e-12),
                color=color, lw=1.5, label=label)
    ax.set(xlabel="Frequência (kHz)", ylabel="|1 + (g_A − 1)e^{−jωD}| (dB)",
           title="Resposta estacionária do reforço atrasado")
    ax.grid(alpha=0.2)
    ax.legend(frameon=False, fontsize=8)

    ax = axes[1]
    for delay, color, label in ((768, "#ad4f1d", "768"), (512, "#127774", "512")):
        rows = ltas[ltas["delay_samples"] == delay]
        band = rows.groupby("band_hz")[["ratio_left_db", "ratio_right_db",
                                        "theory_db"]].mean()
        measured = band[["ratio_left_db", "ratio_right_db"]].mean(axis=1)
        ax.plot(band.index / 1000.0, measured, color=color, marker="o", ms=3.5,
                lw=1.4, label=f"medido · {label}")
        ax.plot(band.index / 1000.0, band["theory_db"], color=color, lw=1.0,
                ls="--", alpha=0.8, label=f"teórico · {label}")
    ax.set(xscale="log", xlabel="Frequência (kHz)",
           ylabel="Razão de potência (dB)",
           title="Fonte limpa + cópia atrasada: medido vs estacionário")
    ax.grid(alpha=0.2, which="both")
    ax.legend(frameon=False, fontsize=7, ncol=2)

    ax = axes[2]
    for dyad in sorted(echo["dyad_index"].unique()):
        rows = echo[echo["dyad_index"] == dyad]
        ax.scatter(rows["effective_ms"], rows["LSD_mean_db"], s=18,
                   color=DYAD_COLORS[dyad], marker=DYAD_MARKERS[dyad],
                   alpha=0.35, linewidths=0)
        means = rows.groupby("effective_ms")["LSD_mean_db"].mean()
        ax.plot(means.index, means.values, color=DYAD_COLORS[dyad],
                marker=DYAD_MARKERS[dyad], lw=1.6, ms=4, label=f"Díade {dyad}")
    ax.set(xlabel="Atraso efetivo (ms)", ylabel="LSD alvo (dB)",
           title="Distorção espectral do eco de alvo")
    ax.grid(alpha=0.2)
    ax.legend(frameon=False, fontsize=8)

    save(fig, output, "fig3_spectral")
    plt.close(fig)


def main(args: argparse.Namespace) -> None:
    diag = args.diag.resolve()
    run = args.run.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest = read_json(run / "manifest.json")
    figure_delay(diag, manifest, output, degrees=args.degrees)
    figure_gated(diag, run, output)
    figure_spectral(diag, manifest, output)
    print(f"figures written to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diag", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--degrees", type=int, default=60)
    args = parser.parse_args()
    main(args)
