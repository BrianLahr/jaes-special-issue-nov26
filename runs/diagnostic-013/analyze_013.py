"""diagnostic-013 analysis: B of the six final nets and the preregistered hypotheses H1-H3b.

Usage:  python analyze_013.py <scores root> [--out <dir>]

<scores root>/<NET>/score-<run>/scores.json, the layout run_final_nets.py writes (runs: d00, d04, d10, lote1).
Only rows with condition NET enter the net columns; ORACLE_D_A (same delivery delay as the net) and ORACLE0_A
are reported beside them. Confidence intervals: 95 % percentile bootstrap that resamples dyads (clusters), with
the scenes of a resampled dyad kept together. Paired differences are taken scene by scene before resampling.
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

NETS = ["NET-RAW", "SMALL-RAW", "SMALL-RAW-JIT4", "SMALL-RAW-L16", "SMALL-REF-L16", "SMALL-REF-JIT4-L16"]
RUNS = {"d00": 0, "d04": 4, "d10": 10, "lote1": 0}
GAINS = [20.0, 10.0]
N_BOOT = 10000


def load(root: Path):
    """{(net, run): {(condition, G, case_id): (B, dyad)}} and the delivery delay of each net."""
    data, delay = {}, {}
    for net in NETS:
        for run in RUNS:
            p = root / net / f"score-{run}" / "scores.json"
            if not p.exists():
                continue
            js = json.loads(p.read_text(encoding="utf-8"))
            delay[net] = js.get("delivery_samples")
            data[(net, run)] = {(r["condition"], float(r["G_dB"]), r["case_id"]): (r["B"], f"{run}:{r['dyad_index']}")
                                for r in js["rows"]}
    return data, delay


def boot(values: np.ndarray, clusters: np.ndarray, seed=0):
    """Mean and dyad-cluster bootstrap 95 % CI."""
    rng = np.random.default_rng(seed)
    ids = np.unique(clusters)
    groups = [values[clusters == c] for c in ids]
    sums = np.array([g.sum() for g in groups]); counts = np.array([len(g) for g in groups])
    pick = rng.integers(0, len(ids), size=(N_BOOT, len(ids)))
    means = sums[pick].sum(1) / counts[pick].sum(1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    per_dyad = sums / counts
    return values.mean(), lo, hi, int((per_dyad > 0).sum()), len(ids)


def column(data, net, runs, cond, G):
    rows = [(v[0], v[1], k[2], run) for run in runs for k, v in data.get((net, run), {}).items()
            if k[0] == cond and k[1] == G]
    return rows


def paired(data, a, b, runs, G):
    """Scene-by-scene B(a) - B(b), NET rows, over the scenes both nets have."""
    out = []
    for run in runs:
        da, db = data.get((a, run)), data.get((b, run))
        if not da or not db:
            continue
        for k, (ba, dyad) in da.items():
            if k[0] == "NET" and k[1] == G and k in db:
                out.append((ba - db[k][0], dyad))
    return out


def fmt(stats):
    m, lo, hi, pos, n = stats
    return f"{m:+.3f} [{lo:+.3f}; {hi:+.3f}] ({pos}/{n})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "tables")
    a = ap.parse_args()
    data, delay = load(a.root)
    a.out.mkdir(parents=True, exist_ok=True)
    have = sorted({n for n, _ in data}, key=NETS.index)
    lines = [f"# diagnostic-013: B por rede (gerado por analyze_013.py a partir de {a.root})", "",
             f"Redes com escore: {', '.join(have)}. Média de B [IC 95% bootstrap por díade] (díades com média > 0 / díades).", ""]
    long_rows = []

    # Table 1: NET B per net, run and G, with the same-delay oracle and ORACLE0.
    for G in GAINS:
        lines += [f"## G = {G:.0f} dB", "", "| Rede | D | " + " | ".join(RUNS) + " | 0° (36 cenas) |",
                  "|---|---|" + "---|" * (len(RUNS) + 1)]
        for net in have:
            cells = []
            for run in list(RUNS) + ["pooled0"]:
                runs = ["d00", "lote1"] if run == "pooled0" else [run]
                r = column(data, net, runs, "NET", G)
                if not r:
                    cells.append("—"); continue
                st = boot(np.array([x[0] for x in r]), np.array([x[1] for x in r]))
                cells.append(fmt(st))
                long_rows.append(dict(net=net, delay=delay.get(net), run=run, G_dB=G, condition="NET", n=len(r),
                                      B=st[0], lo=st[1], hi=st[2], dyads_pos=st[3], dyads=st[4]))
            lines.append(f"| {net} | {delay.get(net)} | " + " | ".join(cells) + " |")
        for cond in ["ORACLE_D_A", "ORACLE0_A"]:
            for d in sorted({delay[n] for n in have}):
                ref = next(n for n in have if delay[n] == d)
                cells = []
                for run in list(RUNS) + ["pooled0"]:
                    runs = ["d00", "lote1"] if run == "pooled0" else [run]
                    r = column(data, ref, runs, cond, G)
                    if not r:
                        cells.append("—"); continue
                    st = boot(np.array([x[0] for x in r]), np.array([x[1] for x in r]))
                    cells.append(f"{st[0]:+.3f}")
                    long_rows.append(dict(net=cond, delay=d, run=run, G_dB=G, condition=cond, n=len(r),
                                          B=st[0], lo=st[1], hi=st[2], dyads_pos=st[3], dyads=st[4]))
                lines.append(f"| {cond} | {d if cond == 'ORACLE_D_A' else 0} | " + " | ".join(cells) + " |")
                if cond == "ORACLE0_A":
                    break
        lines.append("")

    # Hypotheses (preregistration, 09/12/2026).
    def diff(a_, b_, runs, G):
        d = paired(data, a_, b_, runs, G)
        if not d:
            return None
        return boot(np.array([x[0] for x in d]), np.array([x[1] for x in d]))

    tests = [
        ("H1", "SMALL-RAW − NET-RAW, δ = 0°, G = 20 (sustentada se IC inf > −0,01)", "SMALL-RAW", "NET-RAW", ["d00"], 20.0,
         lambda s: s[1] > -0.01),
        ("H1'", "idem, 0° com lote 1 (36 cenas)", "SMALL-RAW", "NET-RAW", ["d00", "lote1"], 20.0, lambda s: s[1] > -0.01),
        ("H2a", "SMALL-RAW-JIT4 − SMALL-RAW, δ = 4°, G = 20 (> 0)", "SMALL-RAW-JIT4", "SMALL-RAW", ["d04"], 20.0, lambda s: s[1] > 0),
        ("H2b", "SMALL-RAW-JIT4 − SMALL-RAW, δ = 10°, G = 20 (> 0)", "SMALL-RAW-JIT4", "SMALL-RAW", ["d10"], 20.0, lambda s: s[1] > 0),
        ("H2c", "SMALL-RAW-JIT4 − SMALL-RAW, δ = 0°, G = 20 (|ΔB| < 0,01)", "SMALL-RAW-JIT4", "SMALL-RAW", ["d00"], 20.0,
         lambda s: abs(s[0]) < 0.01),
        ("H3a", "SMALL-REF-L16 − SMALL-RAW-L16, δ = 0°, G = 20 (> 0)", "SMALL-REF-L16", "SMALL-RAW-L16", ["d00"], 20.0, lambda s: s[1] > 0),
        ("H3b", "SMALL-REF-L16 − SMALL-RAW (L64), δ = 0°, G = 20 (≥ 0)", "SMALL-REF-L16", "SMALL-RAW", ["d00"], 20.0, lambda s: s[0] >= 0),
        ("H3b10", "idem, G = 10", "SMALL-REF-L16", "SMALL-RAW", ["d00"], 10.0, lambda s: s[0] >= 0),
        ("H3c", "SMALL-REF-JIT4-L16 − SMALL-REF-L16, δ = 4°, G = 20 (> 0)", "SMALL-REF-JIT4-L16", "SMALL-REF-L16", ["d04"], 20.0,
         lambda s: s[1] > 0),
        ("H3c0", "SMALL-REF-JIT4-L16 − SMALL-REF-L16, δ = 0°, G = 20 (custo)", "SMALL-REF-JIT4-L16", "SMALL-REF-L16", ["d00"], 20.0,
         lambda s: True),
        ("L16", "SMALL-RAW-L16 − SMALL-RAW (só a janela), δ = 0°, G = 10", "SMALL-RAW-L16", "SMALL-RAW", ["d00"], 10.0, lambda s: True),
    ]
    lines += ["## Hipóteses pré-registradas (diferenças pareadas por cena, IC por díade)", "",
              "| | Teste | ΔB [IC 95%] (díades > 0) | Critério |", "|---|---|---|---|"]
    for tag, text, x, y, runs, G, ok in tests:
        s = diff(x, y, runs, G)
        if s is None:
            lines.append(f"| {tag} | {text} | aguardando escore | — |")
            continue
        lines.append(f"| {tag} | {text} | {fmt(s)} | {'cumprido' if ok(s) else 'não cumprido'} |")
        long_rows.append(dict(net=f"{x} - {y}", delay=None, run="+".join(runs), G_dB=G, condition=tag, n=None,
                              B=s[0], lo=s[1], hi=s[2], dyads_pos=s[3], dyads=s[4]))
    lines += ["", "Com 3 díades por conjunto de 18 cenas, o IC por díade é largo; 0° com o lote 1 junta 6 díades."]

    (a.out / "diagnostic-013.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with (a.out / "diagnostic-013.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(long_rows[0]))
        w.writeheader(); w.writerows(long_rows)
    print((a.out / "diagnostic-013.md").resolve())


if __name__ == "__main__":
    main()
