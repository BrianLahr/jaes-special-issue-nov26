"""Design chart for diagnostic-006/007: tables, figures 1-3 and the requirements table.

Reading rules fixed in runs/diagnostic-006/PREREGISTRATION.md:
* D_max(G): largest grid D such that for every D' <= D the mean B over 18 scenes is > 0
  and the three dyad means are > 0 (strict: 18/18 scenes > 0).
* L_min(D, G): smallest tested L such that every L' >= L (inf > 30 > 20 > 10 > 5) passes
  the same criterion.
* Residual of a real separator: Delta = B_real - B_oracle(D, L_eq), B_oracle linearly
  interpolated in L (dB) between neighbouring grid points at the same D and G.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FS = 44100.0
LAMBDA_TO_G = {1.0: 10.0, 2.0: 14.5}       # lambda=2 -> 14.53 dB, plotted at the 14.5 grid row
SEPARATOR_SOURCES = {96: ROOT / "runs/diagnostic-004/D96/scores.json",
                     192: ROOT / "runs/diagnostic-003/D192/scores.json",
                     768: ROOT / "runs/diagnostic-003/D768/scores.json"}
RUN_DELAY = {"R64": 96, "R128": 192, "R512": 768}
LEAKS = (math.inf, 30.0, 20.0, 10.0, 5.0)


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def leak_value(v) -> float:
    return math.inf if v in ("inf", None) or (isinstance(v, float) and math.isinf(v)) else float(v)


def summarize(rows: list[dict]) -> dict:
    b = np.array([r["B"] for r in rows])
    dyads = [float(np.mean([r["B"] for r in rows if r["dyad_index"] == i])) for i in (1, 2, 3)]
    return dict(mean=float(b.mean()), sd=float(b.std(ddof=1)), n=len(b), positive=int((b > 0).sum()),
                dyads=dyads, passes=bool(b.mean() > 0 and min(dyads) > 0), strict=bool((b > 0).all()))


def grid(rows: list[dict], keys: tuple[str, ...]) -> dict:
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(leak_value(r[k]) if k == "leak_db" else r[k] for k in keys)].append(r)
    return {k: summarize(v) for k, v in groups.items()}


def budget(ok_by_delay: dict[int, bool]) -> int | None:
    best = None
    for d in sorted(ok_by_delay):
        if not ok_by_delay[d]:
            break
        best = d
    return best


def separators() -> list[dict]:
    """Real MASK/AUXIVA at their native D for lambda 1 (10 dB) and 2 (14.53 dB)."""
    out = []
    for delay, path in SEPARATOR_SOURCES.items():
        rows = read(path)["rows"]
        for method in ("MASK", "AUXIVA"):
            for lam, g in LAMBDA_TO_G.items():
                sel = [r for r in rows if r["condition"] == method and float(r["scale"]) == lam
                       and float(r.get("factor", 1.0)) == 1.0]
                if len(sel) != 18:
                    raise ValueError(f"expected 18 rows for {method} D={delay} lambda={lam}, got {len(sel)}")
                out.append(dict(method=method, delay=delay, gain_db=g, lam=lam, **summarize(sel),
                                per_case={r["case_id"]: r["B"] for r in sel}))
    return out


def interpolate_oracle(leak: dict, delay: int, gain: float, l_eq: float) -> float | None:
    points = sorted((l, s["mean"]) for (d, g, l), s in leak.items() if d == delay and g == gain and np.isfinite(l))
    if not points:
        return None
    ls, bs = zip(*points)
    if l_eq >= ls[-1]:
        inf = leak.get((delay, gain, math.inf))
        # between the largest finite L and infinity: interpolate in 1/L (L=inf -> 0)
        if inf is None:
            return bs[-1]
        w = (1 / ls[-1] - 1 / l_eq) / (1 / ls[-1])
        return float(bs[-1] + w * (inf["mean"] - bs[-1]))
    if l_eq <= ls[0]:
        return float(bs[0])  # below the grid: clamp (declared)
    return float(np.interp(l_eq, ls, bs))


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(args) -> None:
    out006, out007 = ROOT / "runs/diagnostic-006", ROOT / "runs/diagnostic-007"
    (out006 / "tables").mkdir(exist_ok=True)
    (out006 / "figures").mkdir(exist_ok=True)
    surface = read(out006 / "surface/scores.json")["rows"]
    s = grid(surface, ("only", "gain_db", "delay"))
    gains = sorted({k[1] for k in s if not k[0]})
    delays = sorted({k[2] for k in s})
    table = []
    for (only, g, d), v in sorted(s.items()):
        table.append(dict(only_reinforcement=only, gain_db=g, delay_samples=d, delay_ms=round(1000 * d / FS, 3),
                          B_mean=v["mean"], B_sd=v["sd"], positive_of_18=v["positive"],
                          dyad1=v["dyads"][0], dyad2=v["dyads"][1], dyad3=v["dyads"][2],
                          passes=v["passes"], strict=v["strict"]))
    write_csv(out006 / "tables/surface.csv", table)
    budgets = []
    for g in gains:
        d_max = budget({d: s[(False, g, d)]["passes"] for d in delays})
        d_strict = budget({d: s[(False, g, d)]["strict"] for d in delays})
        nxt = [d for d in delays if d_max is not None and d > d_max]
        budgets.append(dict(gain_db=g, c_target=10 ** (g / 20) - 1, D_max_samples=d_max,
                            D_max_ms=None if d_max is None else 1000 * d_max / FS,
                            next_grid_samples=nxt[0] if nxt else None,
                            D_max_strict_samples=d_strict,
                            D_max_strict_ms=None if d_strict is None else 1000 * d_strict / FS))
    write_csv(out006 / "tables/latency_budget.csv", budgets)
    seps = separators()
    write_csv(out006 / "tables/separators_on_surface.csv",
              [{k: v for k, v in r.items() if k not in ("per_case", "dyads")} for r in seps])

    leak_rows = None
    if (out007 / "leakage/scores.json").exists():
        leak_rows = read(out007 / "leakage/scores.json")["rows"]
        leak = grid(leak_rows, ("delay", "gain_db", "leak_db"))
        c3 = []
        for (d, g, l), v in leak.items():
            if math.isinf(l):
                ref = s[(False, g, d)]["mean"]
                c3.append(dict(delay=d, gain_db=g, leak_mean=v["mean"], surface_mean=ref,
                               ok=abs(v["mean"] - ref) <= 1e-12))
        write_csv(out007 / "c3_check.csv", c3)
        lt = []
        for (d, g, l), v in sorted(leak.items(), key=lambda kv: (kv[0][0], kv[0][1], -kv[0][2])):
            lt.append(dict(delay_samples=d, delay_ms=round(1000 * d / FS, 3), gain_db=g, leak_db=l,
                           B_mean=v["mean"], B_sd=v["sd"], positive_of_18=v["positive"],
                           dyad1=v["dyads"][0], dyad2=v["dyads"][1], dyad3=v["dyads"][2], passes=v["passes"]))
        (out007 / "tables").mkdir(exist_ok=True)
        write_csv(out007 / "tables/leakage_surface.csv", lt)
        lmins = []
        for d in sorted({k[0] for k in leak}):
            for g in sorted({k[1] for k in leak}):
                passing = None
                for l in LEAKS:  # inf, 30, 20, 10, 5
                    if not leak[(d, g, l)]["passes"]:
                        break
                    passing = l
                lmins.append(dict(delay_samples=d, delay_ms=round(1000 * d / FS, 3), gain_db=g,
                                  L_min_db=passing))
        write_csv(out007 / "tables/leakage_budget.csv", lmins)
    sep_leak = None
    if (out007 / "separator_leakage.json").exists():
        sep_leak = read(out007 / "separator_leakage.json")["rows"]
        placement = []
        for run, delay in RUN_DELAY.items():
            for method in ("MASK", "AUXIVA"):
                sel = [r for r in sep_leak if r["run"] == run and r["method"] == method]
                vals = np.array([r["A_leak_eq_dB"] for r in sel])
                row = dict(run=run, delay_samples=delay, method=method, n=len(sel),
                           L_eq_median=float(np.median(vals)), L_eq_q25=float(np.percentile(vals, 25)),
                           L_eq_q75=float(np.percentile(vals, 75)),
                           retention_median=float(np.median([r["A_retention_dB"] for r in sel])),
                           sar_median=float(np.median([r["A_sar_dB"] for r in sel])),
                           inverted=int(sum(r["A_inverted"] or r["A_leak_eq_dB"] < 0 for r in sel)))
                if leak_rows is not None and delay in {k[0] for k in leak}:
                    for lam, g in LAMBDA_TO_G.items():
                        real = next(x for x in seps if x["method"] == method and x["delay"] == delay
                                    and x["gain_db"] == g)
                        predicted = interpolate_oracle(leak, delay, g, row["L_eq_median"])
                        row[f"B_real_{g}"] = real["mean"]
                        row[f"B_oracle_at_Leq_{g}"] = predicted
                        row[f"residual_{g}"] = None if predicted is None else real["mean"] - predicted
                placement.append(row)
        write_csv(out007 / "tables/separator_placement.csv", placement)
    figures(out006, out007, s, gains, delays, budgets, seps, leak_rows, sep_leak)
    print(json.dumps(budgets, indent=1))


def figures(out006, out007, s, gains, delays, budgets, seps, leak_rows, sep_leak) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import TwoSlopeNorm

    ms = np.array(delays) / FS * 1000
    z = np.array([[s[(False, g, d)]["mean"] for d in delays] for g in gains])
    ok = np.array([[s[(False, g, d)]["passes"] for d in delays] for g in gains], dtype=float)
    norm = TwoSlopeNorm(vcenter=0.0, vmin=min(-0.13, z.min()), vmax=max(0.21, z.max()))
    fig, ax = plt.subplots(figsize=(7.4, 4.6))
    x_idx = np.arange(len(delays))
    mesh = ax.pcolormesh(np.arange(len(delays) + 1) - 0.5, np.arange(len(gains) + 1) - 0.5, z,
                         cmap="RdBu", norm=norm, shading="flat")
    for i, g in enumerate(gains):
        for j, d in enumerate(delays):
            v = s[(False, g, d)]
            ax.text(j, i, f"{v['mean']:+.2f}\n{v['positive']}/18", ha="center", va="center", fontsize=6.5,
                    color="black" if abs(v["mean"]) < 0.12 else "white")
    ax.contour(x_idx, np.arange(len(gains)), z, levels=[0], colors="k", linewidths=1.4)
    ax.contour(x_idx, np.arange(len(gains)), ok, levels=[0.5], colors="k", linewidths=1.0, linestyles="--")
    # staircase: latency budget D_max(G)
    for i, b in enumerate(budgets):
        if b["D_max_samples"] is not None:
            j = delays.index(b["D_max_samples"])
            ax.plot([j + 0.5, j + 0.5], [i - 0.5, i + 0.5], color="gold", lw=3)
    markers = {"MASK": "o", "AUXIVA": "s"}
    for r in seps:
        j = delays.index(r["delay"])
        i = gains.index(r["gain_db"])
        ax.scatter(j + (0.3 if r["method"] == "AUXIVA" else -0.3), i - 0.3, marker=markers[r["method"]], s=45,
                   c=[r["mean"]], cmap="RdBu", norm=norm, edgecolors="k", linewidths=1.2, zorder=5)
    ax.set_xticks(x_idx, [f"{m:.2f}" for m in ms], fontsize=8)
    ax.set_yticks(np.arange(len(gains)), [f"{g:g}" for g in gains])
    ax.set_xlabel("Atraso do ramo de reforço D (ms)  [eixo por índice da grade]")
    ax.set_ylabel("Ganho máximo de atenção G (dB)")
    sec = ax.secondary_yaxis("right", functions=(lambda i: i, lambda i: i))
    sec.set_yticks(np.arange(len(gains)), [f"{10 ** (g / 20) - 1:.2f}" for g in gains])
    sec.set_ylabel("razão reforço/direto c = g_A − 1")
    fig.colorbar(mesh, ax=ax, pad=0.13, label="B = ΔMBSTOI médio (18 cenas)")
    ax.set_title("Carta de projeto: oráculo perfeito. — B=0; -- 3 díades>0; amarelo: D_max(G)\n"
                 "marcadores: MASK (○) e AuxIVA (□) reais no D nativo", fontsize=8.5)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(out006 / f"figures/fig1_design_chart.{ext}", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4.2))
    colors = plt.cm.viridis(np.linspace(0, 0.9, len(gains)))
    for c, g in zip(colors, gains):
        ax.plot(ms, [s[(False, g, d)]["mean"] for d in delays], "o-", color=c, ms=3, label=f"{g:g} dB")
    for g, ls in ((10.0, "--"), (14.5, ":")):
        ax.plot(ms, [s[(True, g, d)]["mean"] for d in delays], ls, color="0.3", lw=1.6,
                label=f"só reforço {g:g} dB")
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xscale("symlog", linthresh=1)
    ax.set_xlabel("D (ms)")
    ax.set_ylabel("B (ΔMBSTOI)")
    ax.legend(fontsize=7, ncol=2)
    ax.grid(alpha=0.3)
    ax.set_title("Direto + reforço (pente) × só reforço (penalidade da métrica ao atraso)", fontsize=9)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(out006 / f"figures/fig2_B_vs_D.{ext}", dpi=200)
    plt.close(fig)

    if leak_rows is None:
        return
    (out007 / "figures").mkdir(exist_ok=True)
    leak = grid(leak_rows, ("delay", "gain_db", "leak_db"))
    ld = sorted({k[0] for k in leak})
    ll = [math.inf, 30.0, 20.0, 10.0, 5.0]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
    placement = {}
    if sep_leak is not None:
        for run, delay in RUN_DELAY.items():
            for method in ("MASK", "AUXIVA"):
                v = np.array([r["A_leak_eq_dB"] for r in sep_leak if r["run"] == run and r["method"] == method])
                placement[(delay, method)] = (np.median(v), np.percentile(v, 25), np.percentile(v, 75))
    for ax, g in zip(axes, (10.0, 14.5)):
        zz = np.array([[leak[(d, g, l)]["mean"] for d in ld] for l in ll])
        mesh = ax.pcolormesh(np.arange(len(ld) + 1) - 0.5, np.arange(len(ll) + 1) - 0.5, zz, cmap="RdBu",
                             norm=norm, shading="flat")
        ax.contour(np.arange(len(ld)), np.arange(len(ll)), zz, levels=[0], colors="k")
        for i, l in enumerate(ll):
            for j, d in enumerate(ld):
                v = leak[(d, g, l)]
                ax.text(j, i, f"{v['mean']:+.2f}\n{v['positive']}/18", ha="center", va="center", fontsize=6.5)

        def y_of(l_db):  # map a dB value to the row axis (inf at 0, 30 at 1, ..., 5 at 4)
            finite = [30.0, 20.0, 10.0, 5.0]
            if l_db >= 30:
                return max(0.0, 1 - (l_db - 30) / 30)
            return 1 + float(np.interp(-l_db, [-30, -20, -10, -5], [0, 1, 2, 3]))

        for (delay, method), (med, q1, q3) in placement.items():
            if delay not in ld:
                continue
            j = ld.index(delay) + (0.25 if method == "AUXIVA" else -0.25)
            real = next(x for x in seps if x["method"] == method and x["delay"] == delay and x["gain_db"] == g)
            ax.errorbar(j, y_of(med), yerr=[[y_of(med) - y_of(q3)], [y_of(q1) - y_of(med)]], fmt="none",
                        ecolor="k", lw=1)
            ax.scatter(j, y_of(med), marker="o" if method == "MASK" else "s", s=60, c=[real["mean"]],
                       cmap="RdBu", norm=norm, edgecolors="k", zorder=5)
        ax.set_xticks(np.arange(len(ld)), [f"{1000 * d / FS:.2f}" for d in ld])
        ax.set_yticks(np.arange(len(ll)), ["∞", "30", "20", "10", "5"])
        ax.set_xlabel("D (ms)")
        ax.set_title(f"G = {g:g} dB", fontsize=9)
    axes[0].set_ylabel("vazamento simétrico L (dB)")
    fig.colorbar(mesh, ax=axes, label="B (ΔMBSTOI)")
    fig.suptitle("Vazamento × latência; MASK (○) e AuxIVA (□) em (D, mediana de L_eq), barra = IQR", fontsize=9)
    for ext in ("png", "pdf"):
        fig.savefig(out007 / f"figures/fig3_leakage_latency.{ext}", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    main(argparse.ArgumentParser(description=__doc__).parse_args())
