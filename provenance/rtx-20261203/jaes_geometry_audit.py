"""Audit measured two-source geometries and the *analytic* AAR gain rule.

No audio is rendered, no intelligibility is measured and no head movement is
simulated. Azimuths and yaw are expressed in the fixed head/SOFA frame.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import h5py
import numpy as np


def wrap(angle_deg: float) -> float:
    """Map an azimuth to [-180, 180)."""
    return (float(angle_deg) + 180.0) % 360.0 - 180.0


def gaussian_gain_db(source_deg: float, yaw_deg: float,
                     sigma_deg: float, maximum_db: float = 10.0) -> float:
    if not all(np.isfinite(x) for x in (source_deg, yaw_deg, sigma_deg, maximum_db)):
        raise ValueError("nonfinite gain parameter")
    if sigma_deg <= 0 or maximum_db < 0:
        raise ValueError("sigma must be positive and maximum gain nonnegative")
    return float(maximum_db * np.exp(-0.5 * (wrap(source_deg - yaw_deg) / sigma_deg) ** 2))


def candidate_pair(midpoint_deg: float, separation_deg: float) -> tuple[float, float]:
    """A and B are ordered; A is the target (+ separation/2)."""
    if not np.isfinite(midpoint_deg) or not np.isfinite(separation_deg):
        raise ValueError("nonfinite geometry")
    if not 0 < separation_deg <= 180:
        raise ValueError("separation must be in (0, 180] degrees")
    return wrap(midpoint_deg + separation_deg / 2), wrap(midpoint_deg - separation_deg / 2)


def measured_azimuths(sofa: Path, distance_m: float,
                      tolerance_m: float = 0.05) -> list[float]:
    """List exact recorded horizontal azimuths at the requested distance."""
    if not np.isfinite(distance_m) or distance_m <= 0 or tolerance_m <= 0:
        raise ValueError("invalid distance or tolerance")
    with h5py.File(sofa, "r") as dataset:
        source = dataset["SourcePosition"]
        kind = source.attrs.get("Type", "")
        units = source.attrs.get("Units", "")
        if isinstance(kind, bytes):
            kind = kind.decode()
        if isinstance(units, bytes):
            units = units.decode()
        if "spherical" not in str(kind).lower() or "degree" not in str(units).lower():
            raise ValueError("expected spherical SOFA SourcePosition in degrees")
        positions = np.asarray(source, dtype=np.float64)
        if positions.ndim != 2 or positions.shape[1] < 3 or not np.isfinite(positions).all():
            raise ValueError("expected finite azimuth/elevation/distance positions")
        eligible = positions[(np.abs(positions[:, 1]) <= 0.1)
                             & (np.abs(positions[:, 2] - distance_m) <= tolerance_m)]
    azimuths = sorted(wrap(float(x)) for x in eligible[:, 0])
    if any(abs(wrap(b - a)) < 0.2 for a, b in zip(azimuths, azimuths[1:])):
        raise ValueError("duplicate measured horizontal azimuth; select another HATS/distance")
    if len(azimuths) > 1 and abs(wrap(azimuths[0] - azimuths[-1])) < 0.2:
        raise ValueError("duplicate azimuth across the -180/180 boundary")
    return azimuths


def match_angle(requested: float, measured: list[float], tolerance_deg: float) -> float | None:
    matches = [az for az in measured if abs(wrap(az - requested)) <= tolerance_deg]
    if len(matches) > 1:
        raise ValueError(f"ambiguous SOFA azimuth for {requested} degrees")
    return matches[0] if matches else None


def evaluate_grid(measured: list[float], separations: list[float],
                  midpoints: list[float], sigmas: list[float],
                  yaw_absolute: list[float], yaw_offsets_a: list[float],
                  tolerance_deg: float = 0.1, maximum_db: float = 10.0
                  ) -> tuple[list[dict], list[dict]]:
    """Return analytic rows and explicitly missing source geometries."""
    if tolerance_deg <= 0 or tolerance_deg >= 0.2:
        raise ValueError("matching tolerance must be in (0, 0.2) degrees")
    if not all(np.isfinite(x) and x > 0 for x in sigmas):
        raise ValueError("sigma must be finite and positive")
    if not all(np.isfinite(x) for x in (*midpoints, *yaw_absolute, *yaw_offsets_a)):
        raise ValueError("nonfinite angle")
    if not yaw_absolute and not yaw_offsets_a:
        raise ValueError("specify at least one yaw")
    if not np.isfinite(maximum_db) or maximum_db < 0:
        raise ValueError("invalid maximum gain")
    rows, unavailable = [], []
    for separation in separations:
        for midpoint in midpoints:
            requested_a, requested_b = candidate_pair(midpoint, separation)
            a = match_angle(requested_a, measured, tolerance_deg)
            b = match_angle(requested_b, measured, tolerance_deg)
            if a is None or b is None or abs(wrap(a - b)) < 0.2:
                unavailable.append({"separation_deg": separation, "midpoint_deg": midpoint,
                                    "requested_A_deg": requested_a, "requested_B_deg": requested_b,
                                    "available_A": a is not None, "available_B": b is not None})
                continue
            # Both yaw types are intentional: a fixed head-forward direction
            # exposes absolute position; target-relative yaw tests alignment.
            choices = [("head_fixed", yaw) for yaw in yaw_absolute]
            choices += [("relative_to_A", wrap(a + offset)) for offset in yaw_offsets_a]
            for mode, yaw in choices:
                for sigma in sigmas:
                    gain_a = gaussian_gain_db(a, yaw, sigma, maximum_db)
                    gain_b = gaussian_gain_db(b, yaw, sigma, maximum_db)
                    rows.append({"separation_deg": separation, "midpoint_deg": midpoint,
                                 "source_A_deg": a, "source_B_deg": b,
                                 "yaw_rule": mode, "yaw_deg": yaw, "sigma_deg": sigma,
                                 "gain_A_dB": gain_a, "gain_B_dB": gain_b,
                                 "delta_TIR_oracle_dB": gain_a - gain_b})
    return rows, unavailable


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sofa", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True,
                   help="new directory; existing directories are refused")
    p.add_argument("--distance-m", type=float, default=1.7)
    p.add_argument("--separations", nargs="+", type=float, default=[30, 60, 90, 120, 180])
    p.add_argument("--midpoints", nargs="+", type=float,
                   default=list(range(-150, 181, 30)))
    p.add_argument("--sigmas", nargs="+", type=float, default=[5, 10, 20, 30, 45, 60, 90])
    p.add_argument("--yaw-absolute", nargs="*", type=float, default=[0])
    p.add_argument("--yaw-offsets-a", nargs="*", type=float, default=[-30, -15, 0, 15, 30])
    args = p.parse_args()
    sofa = args.sofa.resolve(strict=True)
    measured = measured_azimuths(sofa, args.distance_m)
    rows, unavailable = evaluate_grid(measured, args.separations, args.midpoints,
                                      args.sigmas, args.yaw_absolute, args.yaw_offsets_a)
    if not rows:
        raise ValueError("none of the requested geometries exists in this SOFA")
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"choose a new output directory: {output}")
    with sofa.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    output.mkdir(parents=True)
    with (output / "gain_grid.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    inventory = {"sofa": str(sofa), "sofa_sha256": digest,
                 "distance_m": args.distance_m, "measured_horizontal_azimuths_deg": measured,
                 "requested_separations_deg": args.separations,
                 "requested_midpoints_deg": args.midpoints, "sigmas_deg": args.sigmas,
                 "yaw_absolute_deg": args.yaw_absolute,
                 "yaw_offsets_from_A_deg": args.yaw_offsets_a,
                 "available_geometries": len(rows) // (len(args.sigmas) *
                      (len(args.yaw_absolute) + len(args.yaw_offsets_a))),
                 "unavailable_geometries": unavailable,
                 "interpretation": "Analytic gains only; no audio, HRIR convolution, "
                                   "intelligibility, head motion, or separator evaluation."}
    (output / "geometry_inventory.json").write_text(
        json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "rows": len(rows),
                      "available_geometries": inventory["available_geometries"],
                      "unavailable_geometries": len(unavailable)}), flush=True)


if __name__ == "__main__":
    main()
