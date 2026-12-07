"""diagnostic-009 report: MASK/AUXIVA with a wrong look-direction template (delta = 4, 10 deg).

Reading rules fixed in runs/diagnostic-009/PREREGISTRATION.md:
* Primary contrast: Delta B_MASK(delta) = B_MASK(delta) - B_MASK(0), paired by scene, lambda = 1 and 2.
  B(0) is the frozen score of runs/diagnostic-004/D96 (validation-lowlat-64).
* delta_max(lambda): largest tested delta such that the mean B of the MASK stays > 0 and the
  three dyad means stay > 0 (same criterion as D_max in diagnostic-006).
* Secondary: AUXIVA label change (first identity decision) and the change in MASK L_eq.
* H16: B predicted by the diagnostic-007 oracle surface at (D = 96, L_eq(delta)), compared with
  the residual of the MASK at delta = 0.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from aar_pilot.report_surface import (LAMBDA_TO_G, grid, interpolate_oracle, read, summarize,
                                      write_csv)

ROOT = Path(__file__).resolve().parents[1]
RUNS = {0: "validation-lowlat-64", 4: "validation-lowlat-64-T4", 10: "validation-lowlat-64-T10"}
SCORES = {0: ROOT / "runs/diagnostic-004/D96/scores.json",
          4: ROOT / "runs/diagnostic-009/T4/D96/scores.json",
          10: ROOT / "runs/diagnostic-009/T10/D96/scores.json"}
LEAKAGE = {0: (ROOT / "runs/diagnostic-007/separator_leakage.json", "R64"),
           4: (ROOT / "runs/diagnostic-009/separator_leakage.json", "T4"),
           10: (ROOT / "runs/diagnostic-009/separator_leakage.json", "T10")}
LAMBDAS = (1.0, 1.5, 2.0, 3.0)


def rows_for(delta: int, method: str, lam: float) -> dict[str, dict]:
    sel = [r for r in read(SCORES[delta])["rows"] if r["condition"] == method
           and r["scale"] != "inf" and float(r["scale"]) == lam and float(r.get("factor", 1.0)) == 1.0]
    if len(sel) != 18:
        raise ValueError(f"expected 18 rows for {method} delta={delta} lambda={lam}, got {len(sel)}")
    return {r["case_id"]: r for r in sel}


def leakage(delta: int, method: str) -> dict[str, dict]:
    path, run = LEAKAGE[delta]
    sel = [r for r in read(path)["rows"] if r["run"] == run and r["method"] == method]
    if len(sel) != 18:
        raise ValueError(f"expected 18 leakage rows for {method} delta={delta}, got {len(sel)}")
    return {r["case_id"]: r for r in sel}


def assignment(delta: int) -> dict[str, str]:
    out = {}
    for path in sorted((ROOT / "runs" / RUNS[delta] / "records").glob("*.json")):
        ident = read(path)["methods"]["AUXIVA"].get("identity", {})
        costs = ident.get("assignment_costs_dB_identity_swap")
        out[path.stem] = "none" if costs is None else ("identity" if costs[0] <= costs[1] else "swap")
    return out


def main(args) -> None:
    out = args.output
    (out / "tables").mkdir(parents=True, exist_ok=True)
    leak_surface = grid(read(ROOT / "runs/diagnostic-007/leakage/scores.json")["rows"],
                        ("delay", "gain_db", "leak_db"))

    summary, contrasts, by_sep, placement = [], [], [], []
    for method in ("MASK", "AUXIVA"):
        for lam in LAMBDAS:
            base = rows_for(0, method, lam)
            for delta in (0, 4, 10):
                cur = rows_for(delta, method, lam)
                s = summarize(list(cur.values()))
                summary.append(dict(method=method, lam=lam, delta_deg=delta, B_mean=s["mean"], B_sd=s["sd"],
                                    positive_of_18=s["positive"], dyad1=s["dyads"][0], dyad2=s["dyads"][1],
                                    dyad3=s["dyads"][2], passes=s["passes"], strict=s["strict"]))
                if delta == 0:
                    continue
                d = np.array([cur[c]["B"] - base[c]["B"] for c in sorted(base)])
                contrasts.append(dict(method=method, lam=lam, delta_deg=delta, dB_mean=float(d.mean()),
                                      dB_sd=float(d.std(ddof=1)), negative_of_18=int((d < 0).sum()),
                                      dB_min=float(d.min()), dB_max=float(d.max())))
                for sep in (20, 60, 120):
                    ds = [cur[c]["B"] - base[c]["B"] for c in base if base[c]["separation_deg"] == sep]
                    by_sep.append(dict(method=method, lam=lam, delta_deg=delta, separation_deg=sep,
                                       n=len(ds), dB_mean=float(np.mean(ds))))
    for method in ("MASK", "AUXIVA"):
        res0 = {}
        for delta in (0, 4, 10):
            lk = leakage(delta, method)
            l_eq = float(np.median([r["A_leak_eq_dB"] for r in lk.values()]))
            row = dict(method=method, delta_deg=delta, L_eq_median=l_eq,
                       L_eq_q25=float(np.percentile([r["A_leak_eq_dB"] for r in lk.values()], 25)),
                       L_eq_q75=float(np.percentile([r["A_leak_eq_dB"] for r in lk.values()], 75)),
                       retention_median=float(np.median([r["A_retention_dB"] for r in lk.values()])),
                       sar_median=float(np.median([r["A_sar_dB"] for r in lk.values()])),
                       inverted=int(sum(bool(r["A_inverted"]) for r in lk.values())))
            for lam, g in LAMBDA_TO_G.items():
                b = summarize(list(rows_for(delta, method, lam).values()))["mean"]
                pred = interpolate_oracle(leak_surface, 96, g, l_eq)
                row[f"B_real_{g}"] = b
                row[f"B_oracle_at_Leq_{g}"] = pred
                row[f"residual_{g}"] = b - pred
                if delta == 0:
                    res0[g] = b - pred
                row[f"abs_residual_minus_delta0_{g}"] = abs(b - pred) - abs(res0[g])
            placement.append(row)

    labels = {d: assignment(d) for d in (0, 4, 10)}
    changes = [dict(delta_deg=d, changed_vs_delta0=sum(labels[d][c] != labels[0][c] for c in labels[0]),
                    swap=sum(v == "swap" for v in labels[d].values()),
                    identity=sum(v == "identity" for v in labels[d].values()),
                    none=sum(v == "none" for v in labels[d].values())) for d in (0, 4, 10)]

    dmax = []
    for lam in LAMBDAS:
        ok = {r["delta_deg"]: r["passes"] for r in summary if r["method"] == "MASK" and r["lam"] == lam}
        strict = {r["delta_deg"]: r["strict"] for r in summary if r["method"] == "MASK" and r["lam"] == lam}

        def largest(flags):
            best = None
            for d in (0, 4, 10):
                if not flags[d]:
                    break
                best = d
            return best
        dmax.append(dict(lam=lam, delta_max=largest(ok), delta_max_strict=largest(strict)))

    write_csv(out / "tables/summary.csv", summary)
    write_csv(out / "tables/contrasts.csv", contrasts)
    write_csv(out / "tables/contrasts_by_separation.csv", by_sep)
    write_csv(out / "tables/placement.csv", placement)
    write_csv(out / "tables/auxiva_labels.csv", changes)
    write_csv(out / "tables/delta_max.csv", dmax)
    for name, rows in (("contrasts", contrasts), ("placement", placement), ("labels", changes), ("dmax", dmax)):
        print(f"== {name}")
        for r in rows:
            print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    print("== by separation (MASK)")
    for r in by_sep:
        if r["method"] == "MASK" and r["lam"] in (1.0, 2.0):
            print(r["lam"], r["delta_deg"], r["separation_deg"], round(r["dB_mean"], 4))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "runs/diagnostic-009")
    main(p.parse_args())
