"""diagnostic-012 tables: B by G (mean, dyad-cluster bootstrap 95% CI, n_pos dyads > 0).

Usage: python runs/diagnostic-012/analyze_012.py <dir with scores.csv> <output dir>
Same bootstrap as diagnostic-011 (scene values averaged within a dyad, dyads resampled,
10 000 resamples, seed 20261208, percentile CI).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

N_BOOT, SEED = 10_000, 20261208


def boot(values: np.ndarray) -> tuple[float, float, float, int, int]:
    rng = np.random.default_rng(SEED)
    means = values[rng.integers(0, len(values), (N_BOOT, len(values)))].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(values.mean()), float(lo), float(hi), int((values > 0).sum()), len(values)


def table(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    out = []
    for key, g in df.groupby(keys, sort=True):
        per_dyad = g.groupby("dyad")["B"].mean().to_numpy()
        m, lo, hi, pos, n = boot(per_dyad)
        out.append(dict(zip(keys, key if isinstance(key, tuple) else (key,))) |
                    dict(B_mean=m, ci_low=lo, ci_high=hi, n_pos=pos, n_dyads=n, n_scenes=len(g)))
    return pd.DataFrame(out)


def main(src: Path, dst: Path) -> None:
    df = pd.read_csv(src / "scores.csv", keep_default_na=False)
    df = df[df["condition"] != "UNPROC"].copy()
    df["G"] = np.where(df["only_reinforcement"].astype(str) == "True", "only@" + df["G_dB"].astype(str),
                       df["G_dB"].astype(str))
    dst.mkdir(parents=True, exist_ok=True)
    sep = table(df[df.block == "separators"], ["condition", "delay_samples", "G"])
    nets = df[df.block == "nets"].copy()
    nets["arm"] = np.where(nets["condition"] == "NET", nets["net"], nets["condition"])
    net = table(nets, ["arm", "offset_deg", "G"])
    sep.to_csv(dst / "gain_separators.csv", index=False)
    net.to_csv(dst / "gain_nets.csv", index=False)
    pd.set_option("display.width", 200)
    fmt = lambda t: t.assign(B=t.apply(lambda r: f"{r.B_mean:+.3f} [{r.ci_low:+.3f}; {r.ci_high:+.3f}] {r.n_pos}/{r.n_dyads}", axis=1))
    print(fmt(sep).pivot(index=["condition", "delay_samples"], columns="G", values="B").to_string())
    print(fmt(net).pivot(index=["arm", "offset_deg"], columns="G", values="B").to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
