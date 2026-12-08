"""diagnostic-011: pool the original 3 dyads with the scene-pool batches; dyad-cluster bootstrap CIs.

Batch 0 = the original pilots (runs/diagnostic-003, -004, -006, -007 in this repository).
Batches 1..K = diagnostic-011 outputs copied from the RTX into ``--batches`` with layout
    lambda/b<K>/D<delay>/scores.json, surface/b<K>/scores.json, leakage/b<K>/scores.json,
    separator_leakage/b<K>.json
The unit is the dyad (speaker pair; its 6 geometries share the same speech): scene values are
averaged within a dyad, then dyads are resampled with replacement (percentile 95% CI,
10 000 resamples, fixed seed). Pre-registration: runs/diagnostic-011/PREREGISTRATION.md.

Everything is reported against the effective target gain, not lambda. The lambda runs composed
y = x + lambda * sum_i (g_i - 1) s_hat_i with the same attention gains in every scene
(g_A = 10 dB on the target at 0 deg, g_B ~ 0.44 dB on the masker), so lambda and g_A are one
knob: the target receives G = 1 + lambda (g_A - 1). lambda = 0.5, 1, 1.5, 2, 3, 4 are
G = 6.4, 10, 12.6, 14.5, 17.5, 19.7 dB; lambda = inf (direct path dropped) is the high-gain
limit G -> inf (MBSTOI is essentially insensitive to overall level). The masker term scales along with it
(G_B = 1 + lambda (g_B - 1): 0.2 dB at G = 6.4 dB to 1.6 dB at G = 19.7 dB).
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
N_BOOT = 10_000
SEED = 20261208
DELAYS = (96, 192, 768)
ORIGINAL_LAMBDA = {96: "runs/diagnostic-004/D96/scores.json", 192: "runs/diagnostic-003/D192/scores.json",
                   768: "runs/diagnostic-003/D768/scores.json"}
G_A = 10 ** (10 / 20)  # target attention gain of every scene (MAX_GAIN_DB at azimuth 0)


def target_gain_db(scale: float) -> float:
    return math.inf if math.isinf(scale) else round(20 * math.log10(1 + scale * (G_A - 1)), 2)


def gain_label(g: float) -> str:
    return "∞" if math.isinf(g) else f"{g:.1f}".replace(".", ",")


ORIGINAL = dict(surface="runs/diagnostic-006/surface/scores.json", leakage="runs/diagnostic-007/leakage/scores.json",
                separator_leakage="runs/diagnostic-007/separator_leakage.json")


def rows(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["rows"]


def as_float(v):
    return math.inf if v == "inf" else (-math.inf if v == "-inf" else float(v))


def dyad(case_id: str) -> str:
    return case_id.split("_")[0]


def load(batches: Path | None) -> dict[str, pd.DataFrame]:
    lam, sur, leak, sep = [], [], [], []
    for d, rel in ORIGINAL_LAMBDA.items():
        lam += [r | dict(batch=0, delay_samples=d) for r in rows(ROOT / rel)]
    sur += [r | dict(batch=0) for r in rows(ROOT / ORIGINAL["surface"])]
    leak += [r | dict(batch=0) for r in rows(ROOT / ORIGINAL["leakage"])]
    sep += [r | dict(batch=0) for r in rows(ROOT / ORIGINAL["separator_leakage"])]
    found = []
    if batches is not None:
        for folder in sorted((batches / "lambda").glob("b*")):
            k = int(folder.name[1:])
            parts = {d: folder / f"D{d}" / "scores.json" for d in DELAYS}
            extra = {n: batches / n / f"b{k}" / "scores.json" for n in ("surface", "leakage")}
            sl = batches / "separator_leakage" / f"b{k}.json"
            if not all(p.exists() for p in [*parts.values(), *extra.values(), sl]):
                print(f"batch {k}: incomplete, skipped")
                continue
            found.append(k)
            for d, p in parts.items():
                lam += [r | dict(batch=k, delay_samples=d) for r in rows(p)]
            sur += [r | dict(batch=k) for r in rows(extra["surface"])]
            leak += [r | dict(batch=k) for r in rows(extra["leakage"])]
            sep += [r | dict(batch=k) for r in rows(sl)]
    out = {}
    for name, data in (("lambda", lam), ("surface", sur), ("leakage", leak), ("separator_leakage", sep)):
        df = pd.DataFrame(data)
        df["dyad"] = df["case_id"].map(dyad)
        for col in ("scale", "leak_db"):
            if col in df:
                df[col] = df[col].map(as_float)
        out[name] = df
    lam_df = out["lambda"]
    lam_df = lam_df[lam_df["factor"].astype(float) == 1.0]
    # ORACLE0 does not depend on D: the D768 pilot job ran without it, so take it from D96.
    o0 = lam_df[(lam_df.condition == "ORACLE0") & (lam_df.delay_samples == 96)]
    rest = lam_df[lam_df.condition != "ORACLE0"]
    lam_df = pd.concat([rest, *[o0.assign(delay_samples=d) for d in DELAYS]], ignore_index=True)
    lam_df["gain_db"] = lam_df["scale"].map(target_gain_db)
    out["lambda"] = lam_df
    out["batches"] = found
    return out


def boot(values_by_dyad: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    n = len(values_by_dyad)
    idx = rng.integers(n, size=(N_BOOT, n))
    means = values_by_dyad[idx].mean(axis=1)
    return tuple(np.percentile(means, [2.5, 97.5]))


def summarize(df: pd.DataFrame, keys: list[str], value: str = "B", stat: str = "mean") -> pd.DataFrame:
    """Per-dyad mean of ``value`` within each key cell, then a dyad bootstrap of the mean."""
    rng = np.random.default_rng(SEED)
    per_dyad = df.groupby(keys + ["dyad"], dropna=False)[value].agg(stat).reset_index()
    out = []
    for key, g in per_dyad.groupby(keys, dropna=False):
        v = g[value].to_numpy(dtype=float)
        lo, hi = boot(v, rng)
        out.append(dict(zip(keys, key if isinstance(key, tuple) else (key,))) | dict(
            mean=float(v.mean()), ci_lo=lo, ci_hi=hi, n_dyads=len(v), n_positive=int((v > 0).sum())))
    return pd.DataFrame(out)


def contrast(df: pd.DataFrame, keys: list[str], left: str, right: str, by: str = "condition") -> pd.DataFrame:
    """Paired dyad-level difference left - right of B within each key cell."""
    rng = np.random.default_rng(SEED)
    wide = df[df[by].isin([left, right])].groupby(keys + ["dyad", by])["B"].mean().unstack(by).dropna()
    out = []
    for key, g in wide.groupby(level=keys[0] if len(keys) == 1 else list(range(len(keys)))):
        d = (g[left] - g[right]).to_numpy(dtype=float)
        lo, hi = boot(d, rng)
        verdict = "positive" if lo > 0 else ("negative" if hi < 0 else "crosses 0")
        out.append(dict(zip(keys, key if isinstance(key, tuple) else (key,))) | dict(
            contrast=f"{left} - {right}", mean=float(d.mean()), ci_lo=lo, ci_hi=hi, n_dyads=len(d),
            n_positive=int((d > 0).sum()), verdict=verdict))
    return pd.DataFrame(out)


def figures(t: dict[str, pd.DataFrame], folder: Path, n_dyads: int) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    folder.mkdir(parents=True, exist_ok=True)
    lam = t["gain_summary"]
    scales = sorted(g for g in set(lam.gain_db) if not math.isinf(g))
    conds = [c for c in ("ORACLE0", "ORACLE_D", "MASK", "AUXIVA") if c in set(lam.condition)]
    colors = plt.cm.viridis(np.linspace(0.05, 0.9, len(scales)))
    fig, axes = plt.subplots(1, len(conds), figsize=(4 * len(conds), 4), sharey=True)
    for ax, cond in zip(axes, conds):
        for color, s in zip(colors, scales):
            r = lam[(lam.condition == cond) & (lam.gain_db == s)].sort_values("delay_samples")
            ms = r.delay_samples / 44.1
            ax.errorbar(ms, r["mean"], yerr=[r["mean"] - r.ci_lo, r.ci_hi - r["mean"]], marker="o", ms=4,
                        capsize=3, color=color, label=f"G = {gain_label(s)} dB")
        ax.axhline(0, color="black", lw=0.8)
        ax.set_xscale("log")
        ax.set_xticks([2.18, 4.35, 17.4], ["2,18", "4,35", "17,4"])
        ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ax.set_title(cond)
        ax.set_xlabel("latência entregue D (ms)")
    axes[0].set_ylabel(f"B = ΔMBSTOI (média, IC 95%, {n_dyads} díades)")
    axes[-1].legend(fontsize=8)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(folder / f"fig1_B_latency_gain_ci.{ext}", dpi=220, bbox_inches="tight")
    plt.close(fig)

    # B against the effective target gain, one panel per latency (inf drawn at the right edge).
    INF_X = 24.0
    conds = [c for c in ("ORACLE0", "ORACLE_D", "ORACLE_D_GATED", "MASK", "AUXIVA") if c in set(lam.condition)]
    colors = dict(zip(conds, plt.cm.tab10(np.arange(len(conds)))))
    fig, axes = plt.subplots(1, len(DELAYS), figsize=(4.2 * len(DELAYS), 4), sharey=True)
    for ax, d in zip(axes, DELAYS):
        for cond in conds:
            r = lam[(lam.condition == cond) & (lam.delay_samples == d)].copy()
            r["x"] = r.gain_db.map(lambda g: INF_X if math.isinf(g) else g)
            r = r.sort_values("x")
            fin, inf = r[r.x < INF_X], r[r.x == INF_X]
            ax.errorbar(fin.x, fin["mean"], yerr=[fin["mean"] - fin.ci_lo, fin.ci_hi - fin["mean"]], marker="o",
                        ms=3, capsize=2, color=colors[cond], label=cond)
            ax.errorbar(inf.x, inf["mean"], yerr=[inf["mean"] - inf.ci_lo, inf.ci_hi - inf["mean"]], marker="s",
                        ms=4, capsize=2, color=colors[cond], ls="none")
        ax.axhline(0, color="black", lw=0.8)
        ax.axvline(21.8, color="gray", lw=0.6, ls=":")
        ax.set_xticks([6.4, 10, 14.5, 19.7, INF_X], ["6,4", "10", "14,5", "19,7", "∞"])
        ax.set_xlabel("ganho efetivo do alvo G (dB)")
        ax.set_title(f"D = {d / 44.1:.2f} ms".replace(".", ","))
    axes[0].set_ylabel(f"B = ΔMBSTOI (média, IC 95%, {n_dyads} díades)")
    axes[-1].legend(fontsize=8)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(folder / f"fig4_B_vs_gain_ci.{ext}", dpi=220, bbox_inches="tight")
    plt.close(fig)

    s = t["surface_summary"]
    s = s[~s.only.astype(bool)]
    gains = sorted(set(s.gain_db))
    colors = plt.cm.viridis(np.linspace(0, 0.9, len(gains)))
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for c, g in zip(colors, gains):
        r = s[s.gain_db == g].sort_values("delay")
        ms = r.delay / 44.1
        ax.plot(ms, r["mean"], "o-", ms=3, color=c, label=f"{g:g} dB")
        ax.fill_between(ms, r.ci_lo, r.ci_hi, color=c, alpha=0.18, lw=0)
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xlabel("latência D (ms)")
    ax.set_ylabel(f"B do oráculo (média, IC 95%, {n_dyads} díades)")
    ax.legend(title="ganho máximo", fontsize=8)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(folder / f"fig2_surface_B_vs_D_ci.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)

    lk = t["leakage_summary"]
    lk = lk[~lk.only.astype(bool)]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
    for ax, g in zip(axes, (10.0, 14.5)):
        r0 = lk[lk.gain_db == g]
        delays = sorted(set(r0.delay))
        colors = plt.cm.viridis(np.linspace(0, 0.9, len(delays)))
        for c, d in zip(colors, delays):
            r = r0[r0.delay == d].copy()
            r["x"] = r.leak_db.map(lambda v: 45.0 if math.isinf(v) else v)
            r = r.sort_values("x")
            ax.errorbar(r.x, r["mean"], yerr=[r["mean"] - r.ci_lo, r.ci_hi - r["mean"]], marker="o", ms=3,
                        capsize=3, color=c, label=f"D = {d / 44.1:.2f} ms".replace(".", ","))
        ax.axhline(0, color="k", lw=0.8)
        ax.set_xticks([5, 10, 20, 30, 45], ["5", "10", "20", "30", "∞"])
        ax.set_xlabel("vazamento nominal L (dB)")
        ax.set_title(f"G = {g:g} dB".replace(".", ","))
    axes[0].set_ylabel(f"B (média, IC 95%, {n_dyads} díades)")
    axes[-1].legend(fontsize=8)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(folder / f"fig3_leakage_ci.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)


def main(args) -> None:
    data = load(args.batches)
    n_dyads = data["lambda"]["dyad"].nunique()
    print(f"batches used: 0 + {data['batches']}; dyads: {n_dyads}")
    lam = data["lambda"]
    t = {}
    t["gain_summary"] = summarize(lam, ["condition", "delay_samples", "gain_db"])
    t["gain_by_separation"] = summarize(lam, ["condition", "delay_samples", "gain_db", "separation_deg"])
    t["contrasts"] = pd.concat([
        contrast(lam, ["delay_samples", "gain_db"], "MASK", "ORACLE_D"),
        contrast(lam, ["delay_samples", "gain_db"], "AUXIVA", "ORACLE_D"),
        contrast(lam, ["delay_samples", "gain_db"], "MASK", "AUXIVA"),
        contrast(lam, ["delay_samples", "gain_db"], "ORACLE0", "ORACLE_D"),
    ], ignore_index=True)
    gain = []
    for cond in ("MASK", "AUXIVA", "ORACLE_D"):
        sub = lam[lam.condition == cond].copy()
        sub["G"] = sub.gain_db.map(lambda g: f"G={gain_label(g)} dB")
        for g in sorted(set(sub.gain_db) - {10.0}):
            c = contrast(sub[sub.gain_db.isin([10.0, g])].assign(condition=sub.G), ["delay_samples"],
                         f"G={gain_label(g)} dB", "G=10,0 dB")
            gain.append(c.assign(condition=cond, gain_db=g))
    t["gain_contrasts_vs_10dB"] = pd.concat(gain, ignore_index=True)
    t["surface_summary"] = summarize(data["surface"], ["only", "delay", "gain_db"])
    t["leakage_summary"] = summarize(data["leakage"], ["only", "delay", "gain_db", "leak_db"])
    sep = data["separator_leakage"]
    t["separator_leakage"] = pd.concat([
        summarize(sep, ["method", "delay_samples"], "A_leak_eq_dB", "median").assign(quantity="L_eq_dB (per-dyad median)"),
        summarize(sep, ["method", "delay_samples"], "B").assign(quantity="B")], ignore_index=True)
    out = args.output
    (out / "tables").mkdir(parents=True, exist_ok=True)
    for name, table in t.items():
        table.to_csv(out / "tables" / f"{name}.csv", index=False)
    (out / "tables" / "pooled_meta.json").write_text(json.dumps(dict(
        batches=[0, *data["batches"]], n_dyads=int(n_dyads), n_boot=N_BOOT, seed=SEED,
        dyads=sorted(lam["dyad"].unique())), indent=1), encoding="utf-8")
    figures(t, out / "figures", n_dyads)
    print((t["contrasts"].query("gain_db in [10.0, 14.53]")
           [["contrast", "delay_samples", "gain_db", "mean", "ci_lo", "ci_hi", "n_positive", "n_dyads", "verdict"]]
           .round(4).to_string(index=False)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--batches", type=Path, help="local copy of the RTX diagnostic-011 folder")
    p.add_argument("--output", type=Path, default=ROOT / "runs" / "diagnostic-011")
    main(p.parse_args())
