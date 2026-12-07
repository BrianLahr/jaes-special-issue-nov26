"""Equivalent leakage of real separator estimates (diagnostic-007, no MBSTOI).

Places the delivered MASK and AUXIVA estimates of frozen causal runs on the oracle
leakage axis. Definition (written before any measurement; see
runs/diagnostic-006/PREREGISTRATION.md):

For estimate j in {A, B} (k is the other source), ear e, delivered delay D and first
reinforced sample t0 (record ``first_available_sample``, delivered clock), on the
interval t in [t0, N):

    s_hat_j,e[t] = a_jj x_j,e[t - D] + a_jk x_k,e[t - D] + r_j,e[t]      (least squares)

* leak_eq_dB  = 20 log10(|a_jj| / |a_jk|): the nominal symmetric-leakage SDR L of the
  oracle model s_hat_j = x_j + kappa x_k that has the same coefficient ratio;
* retention_dB = 20 log10 |a_jj| (target gain; 0 dB in the oracle);
* sir_dB = 20 log10(|a_jj| ||x_j,e|| / (|a_jk| ||x_k,e||)) over the same interval;
* sar_dB = 10 log10(||a_jj x_j,e + a_jk x_k,e||^2 / ||r_j,e||^2): everything the
  delay-and-leakage model does not represent (distortion, gating, dropped blocks).
Per estimate the two ears are averaged in dB. A negative a_jj or leak_eq_dB < 0 flags a
swapped or inverted identity. The surface placement of a separator is the median over
scenes of leak_eq_dB of estimate A (the reinforced target, weight g_A - 1 = 2.16 against
g_B - 1 = 0.05 for B). Clean stems are used only here, by the evaluator.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

METHODS = ("MASK", "AUXIVA")
EPS = 1e-300


def project(estimate: np.ndarray, target: np.ndarray, other: np.ndarray) -> dict:
    """Least-squares coefficients of one ear of an estimate on the two aligned sources."""
    basis = np.stack((target, other), axis=1)
    coefficients, *_ = np.linalg.lstsq(basis, estimate, rcond=None)
    a_jj, a_jk = (float(c) for c in coefficients)
    fitted = basis @ coefficients
    residual = estimate - fitted
    return dict(a_jj=a_jj, a_jk=a_jk,
                leak_eq_dB=float(20 * np.log10((abs(a_jj) + EPS) / (abs(a_jk) + EPS))),
                retention_dB=float(20 * np.log10(abs(a_jj) + EPS)),
                sir_dB=float(20 * np.log10((abs(a_jj) * np.linalg.norm(target) + EPS)
                                           / (abs(a_jk) * np.linalg.norm(other) + EPS))),
                sar_dB=float(10 * np.log10((np.sum(fitted ** 2) + EPS) / (np.sum(residual ** 2) + EPS))))


def measure(estimates: np.ndarray, a: np.ndarray, b: np.ndarray, delay: int, start: int) -> dict:
    """estimates: (N, 2 sources, 2 ears) on the delivered clock; a, b: (N, 2) source images."""
    n = len(a)
    if estimates.shape != (n, 2, 2) or b.shape != a.shape or not 0 <= delay < n:
        raise ValueError("shape or delay mismatch")
    start = max(int(start), delay)
    if n - start < 2:
        raise ValueError("empty measurement interval")
    window = slice(start, n)
    aligned = slice(start - delay, n - delay)
    sources = (a, b)
    out = {}
    for j, label in enumerate("AB"):
        ears = [project(estimates[window, j, e], sources[j][aligned, e], sources[1 - j][aligned, e])
                for e in range(2)]
        out[label] = {key: float(np.mean([ear[key] for ear in ears])) for key in ears[0]} | dict(
            ears=ears, inverted=any(ear["a_jj"] < 0 for ear in ears))
    out["interval_samples"] = [start, n]
    return out


def main(args: argparse.Namespace) -> None:
    from aar_pilot.run import checked_audio, checksum, read

    rows = []
    for spec in args.run:
        label, path, expected = spec.split("=", 1)[0], *spec.split("=", 1)[1].split("@")
        run = Path(path).resolve()
        if checksum(run / "manifest.json") != expected:
            raise ValueError(f"unexpected manifest for {label}")
        manifest = read(run / "manifest.json")
        for case in manifest["cases"]:
            record = read(run / "records" / f"{case['case_id']}.json")
            scene = run / "scenes" / case["case_id"]
            a = checked_audio(scene / "source_A.wav", record["references_sha256"]["source_A"])
            b = checked_audio(scene / "source_B.wav", record["references_sha256"]["source_B"])
            for method in METHODS:
                info = record["methods"][method]
                hashes = info["source_images_sha256"]
                estimates = np.stack([checked_audio(scene / method / name, hashes[name])
                                      for name in ("estimate_A.wav", "estimate_B.wav")], axis=1)
                if info["first_available_sample"] is None:
                    continue
                result = measure(estimates, a, b, int(info["delay_samples"]),
                                 int(info["first_available_sample"]))
                rows.append(dict(run=label, n_fft=info["n_fft"], delay_samples=info["delay_samples"],
                                 case_id=case["case_id"], dyad_index=case["dyad_index"],
                                 separation_deg=case["separation_deg"], side=case["side"],
                                 method=method, B=info["B"], **{
                                     f"{src}_{k}": v for src in "AB" for k, v in result[src].items()
                                     if k != "ears"}, interval=result["interval_samples"],
                                 ears={src: result[src]["ears"] for src in "AB"}))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(dict(definition=__doc__, rows=rows), indent=1), encoding="utf-8")
    print(f"measured {len(rows)} estimate pairs", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", action="append", required=True,
                        help="LABEL=PATH@MANIFEST_SHA256 (repeat for 512/128/64)")
    parser.add_argument("--output", type=Path, required=True)
    main(parser.parse_args())
