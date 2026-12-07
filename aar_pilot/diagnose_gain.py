"""Gain x delay diagnostic for the causal AAR composition (read-only).

Reuses the frozen validation-002 audio and the six balanced 60-degree scenes.
It never runs a separator, never changes the official MBSTOI, and never opens
the test split. It composes y = x + scale * sum_i (g_i - 1) s_i[n-D] and scores
it against the clean reference A in the official interval.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import numpy as np
import soundfile as sf

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aar_pilot.diagnostics import (  # noqa: E402
    best_energy_lag,
    compose_scaled,
    levels,
    ms_to_samples,
    shift,
)
from aar_pilot.run import (  # noqa: E402
    PARENT_SHA,
    checksum,
    read,
    revision,
    score,
    verify_parent,
)

EXPECTED_MANIFEST = "a03c57856019e5e1600c3ea80c90debe19b486be17391a693ac5b71f0eb998c3"
NOMINAL_DELAYS_MS = (0.0, 2.0, 4.0, 5.805, 8.0, 17.415)
SCALES = (0.25, 0.5, 1.0, 1.5, 2.0)
ALIGN_LAGS = (0, 88, 176, 256, 353, 512, 768)
ALIGN_SUBSET = ("p090-p091_-060", "p092-p093_-060", "p094-p095_-060")
ALIGN_SCALE = 1.0
BASELINE_CALL_SECONDS = 4.7


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")


def load_audio(path: Path, digest: str) -> np.ndarray:
    if checksum(path) != digest:
        raise ValueError(f"archived audio changed: {path}")
    waveform, rate = sf.read(path, always_2d=True, dtype="float64")
    if rate != 44100 or waveform.shape[1] != 2 or not np.isfinite(waveform).all():
        raise ValueError(f"unexpected audio: {path}")
    return waveform


def timed_score(label: str, reference: np.ndarray, waveform: np.ndarray,
                timings: list[dict]) -> float:
    started = perf_counter()
    value = score(reference, waveform)
    timings.append({"label": label, "seconds": perf_counter() - started})
    return value


def sweep_cache(diag001: Path | None) -> dict[str, dict[int, float]]:
    """Load lambda=1 oracle scores keyed by case and integer sample delay."""
    if diag001 is None:
        return {}
    path = diag001 / "tables" / "sweep.json"
    if not path.is_file():
        raise ValueError(f"missing diagnostic-001 sweep table: {path}")
    cached: dict[str, dict[int, float]] = {}
    for row in read(path)["rows"]:
        cached[row["case_id"]] = {
            int(point["delay_samples"]): float(point["Q"])
            for point in row["points"]
        }
    return cached


def main(args: argparse.Namespace) -> None:
    verify_parent(args.parent)
    run = args.run.resolve()
    manifest_path = run / "manifest.json"
    manifest_hash = checksum(manifest_path)
    if manifest_hash != EXPECTED_MANIFEST:
        raise ValueError(f"unexpected frozen manifest: {manifest_hash}")
    manifest = read(manifest_path)
    if manifest["split"] != "validation" or len(manifest["cases"]) != 18:
        raise ValueError("expected the frozen 18-case validation grid")
    rate = manifest["rate_hz"]
    if rate != 44100:
        raise ValueError("unexpected sample rate")

    cases = {case["case_id"]: case for case in manifest["cases"]}
    sweep_cases = sorted(
        (case for case in manifest["cases"] if case["separation_deg"] == 60),
        key=lambda case: case["case_id"],
    )
    if len(sweep_cases) != 6:
        raise ValueError("expected six balanced 60-degree cases")
    if not set(ALIGN_SUBSET).issubset(cases):
        raise ValueError("alignment subset not present in manifest")

    delays = {nominal: ms_to_samples(nominal, rate) for nominal in NOMINAL_DELAYS_MS}
    if len(set(delays.values())) != len(delays):
        raise ValueError("delay grid collapsed to repeated sample counts")

    # Delay consistency across frozen records and the earlier diagnostic.
    delays_seen = set()
    for case in manifest["cases"]:
        record = read(run / "records" / f"{case['case_id']}.json")
        if record["status"] != "valid":
            raise ValueError(f"invalid frozen record: {case['case_id']}")
        delays_seen.add(int(record["methods"]["MASK"]["delay_samples"]))
        if record["methods"]["AUXIVA"]["delay_samples"] != record["methods"]["MASK"]["delay_samples"]:
            raise ValueError(f"methods disagree on delay: {case['case_id']}")
    delay_consistency = {"record_delays_samples": sorted(delays_seen)}

    cached = sweep_cache(args.diag001.resolve() if args.diag001 else None)
    reuse_points = 0
    for case in sweep_cases:
        if case["case_id"] not in cached:
            continue
        for sample in delays.values():
            if sample in cached[case["case_id"]]:
                reuse_points += 1
    new_calls_estimate = (len(sweep_cases) * len(SCALES) * len(delays)
                          - reuse_points
                          + len(ALIGN_SUBSET) * (len(ALIGN_LAGS) - 1) * 2)
    projected_seconds = new_calls_estimate * BASELINE_CALL_SECONDS + 45.0
    if projected_seconds > args.max_seconds:
        raise ValueError(
            f"projected {projected_seconds:.0f}s exceeds max-seconds {args.max_seconds}")

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    for name in ("grid", "alignment", "tables"):
        (output / name).mkdir()

    started_utc = datetime.now(timezone.utc)
    wall_started = perf_counter()
    timings: list[dict] = []

    from importlib import import_module

    mbstoi_impl = import_module("clarity.evaluator.mbstoi.mbstoi")
    mbstoi_utils = import_module("clarity.evaluator.mbstoi.mbstoi_utils")

    diagnostic_manifest = {
        "kind": "causal_aar_gain_delay",
        "created_utc": started_utc.isoformat(),
        "run": str(run),
        "run_manifest_sha256": manifest_hash,
        "run_revision": manifest["revision"],
        "parent_sha": PARENT_SHA,
        "code_revision": revision(ROOT),
        "sample_rate_hz": rate,
        "mbstoi_gridcoarseness": manifest["mbstoi_gridcoarseness"],
        "pyclarity_version": version("pyclarity"),
        "mbstoi_sha256": checksum(Path(mbstoi_impl.__file__)),
        "mbstoi_utils_sha256": checksum(Path(mbstoi_utils.__file__)),
        "nominal_delays_ms": list(NOMINAL_DELAYS_MS),
        "nominal_delays_samples": {str(k): int(v) for k, v in delays.items()},
        "scales": list(SCALES),
        "scenes": [case["case_id"] for case in sweep_cases],
        "alignment_subset": list(ALIGN_SUBSET),
        "alignment_lags_samples": list(ALIGN_LAGS),
        "delay_consistency": delay_consistency,
        "reuse_points": reuse_points,
        "new_mbstoi_calls_estimate": new_calls_estimate,
        "projected_seconds": projected_seconds,
        "max_seconds": args.max_seconds,
        "scope": "validation only; no separator rerun; no test split",
    }
    write_json(output / "manifest.json", diagnostic_manifest)

    def load_case(case: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
        case_id = case["case_id"]
        record = read(run / "records" / f"{case_id}.json")
        scene = run / "scenes" / case_id
        a = load_audio(scene / "source_A.wav", record["references_sha256"]["source_A"])
        b = load_audio(scene / "source_B.wav", record["references_sha256"]["source_B"])
        direct = load_audio(scene / "mixture.wav", record["input_sha256"])
        if not np.array_equal(a + b, direct):
            raise ValueError(f"source images do not reconstruct direct: {case_id}")
        return a, b, direct, record

    def case_meta(case: dict) -> dict:
        return {"case_id": case["case_id"], "dyad_index": case["dyad_index"],
                "separation_deg": case["separation_deg"], "side": case["side"],
                "gains": [float(x) for x in case["gains"]]}

    # 1. Gain x delay grid.
    grid_rows: list[dict] = []
    for case in sweep_cases:
        a, b, direct, record = load_case(case)
        case_id = case["case_id"]
        gains = tuple(float(x) for x in case["gains"])
        unproc = float(record["scores"]["UNPROC"])
        points = []
        for scale in SCALES:
            for nominal in NOMINAL_DELAYS_MS:
                delay = delays[nominal]
                waveform = compose_scaled(direct, a, b, gains, delay, scale)
                level = levels(waveform)
                reused_from = None
                if scale == 1.0 and case_id in cached and delay in cached[case_id]:
                    value = cached[case_id][delay]
                    reused_from = "diagnostic-001 lambda=1"
                else:
                    value = timed_score(
                        f"{case_id}/s{scale}/{delay}", a, waveform, timings)
                points.append({
                    "scale": scale,
                    "nominal_ms": nominal,
                    "delay_samples": delay,
                    "effective_ms": 1000.0 * delay / rate,
                    "Q": value,
                    "benefit_vs_unproc": value - unproc,
                    "reused_from": reused_from,
                    **level,
                })
        payload = case_meta(case) | {"UNPROC": unproc, "points": points}
        write_json(output / "grid" / f"{case_id}.json", payload)
        grid_rows.append(payload)

    write_json(output / "tables" / "grid.json", {"rows": grid_rows})

    # 2. Alignment diagnostic on a deterministic one-scene-per-dyad subset.
    alignment_rows: list[dict] = []
    for case_id in ALIGN_SUBSET:
        case = cases[case_id]
        a, b, direct, record = load_case(case)
        gains = tuple(float(x) for x in case["gains"])
        delay = int(record["methods"]["MASK"]["delay_samples"])
        waveform = compose_scaled(direct, a, b, gains, delay, ALIGN_SCALE)
        official = float(record["scores"][f"ORACLE_D_{delay}"])
        energy_lag = best_energy_lag(a, waveform, max_lag=delay)
        lags = []
        for lag in ALIGN_LAGS:
            if lag == 0:
                q_ref = official
                q_both = official
            else:
                q_ref = timed_score(
                    f"{case_id}/align_ref_{lag}", shift(a, lag), waveform, timings)
                q_both = timed_score(
                    f"{case_id}/align_both_{lag}", shift(a, lag),
                    shift(waveform, lag), timings)
            lags.append({"lag_samples": lag, "Q_ref_shift": q_ref,
                         "Q_both_shift": q_both})
        q_ref_values = [row["Q_ref_shift"] for row in lags]
        best_index = int(np.argmax(q_ref_values))
        payload = case_meta(case) | {
            "scale": ALIGN_SCALE,
            "delay_samples": delay,
            "official_Q": official,
            "energy_lag_samples": energy_lag,
            "energy_lag_Q": lags[[row["lag_samples"] for row in lags].index(energy_lag)]["Q_ref_shift"],
            "optimistic_lag_samples": lags[best_index]["lag_samples"],
            "optimistic_Q": q_ref_values[best_index],
            "lags": lags,
        }
        write_json(output / "alignment" / f"{case_id}.json", payload)
        alignment_rows.append(payload)

    write_json(output / "tables" / "alignment.json", {"rows": alignment_rows})

    # 3. Aggregates.
    def aggregate() -> dict:
        cells = {}
        for row in grid_rows:
            for point in row["points"]:
                cells.setdefault((point["scale"], point["delay_samples"]), []).append(
                    (row["dyad_index"], point))
        table = []
        for (scale, delay) in sorted(cells):
            entries = cells[(scale, delay)]
            benefits = [point["benefit_vs_unproc"] for _, point in entries]
            dyad_means = {}
            for dyad in sorted({dyad for dyad, _ in entries}):
                dyad_means[dyad] = float(np.mean(
                    [point["benefit_vs_unproc"] for d, point in entries if d == dyad]))
            table.append({
                "scale": scale,
                "delay_samples": delay,
                "effective_ms": entries[0][1]["effective_ms"],
                "Q_mean": float(np.mean([point["Q"] for _, point in entries])),
                "benefit_mean": float(np.mean(benefits)),
                "benefit_min": float(np.min(benefits)),
                "benefit_max": float(np.max(benefits)),
                "fraction_positive": float(np.mean([b > 0 for b in benefits])),
                "dyad_benefit_mean": dyad_means,
                "consistent_positive_3_dyads": bool(all(v > 0 for v in dyad_means.values())),
                "max_peak": float(np.max([point["peak"] for _, point in entries])),
                "max_clip_fraction": float(np.max(
                    [point["fraction_abs_ge_1"] for _, point in entries])),
                "mean_rms_dbfs": float(np.mean(
                    [point["rms_dbfs"] for _, point in entries])),
            })
        alignment_summary = []
        for row in alignment_rows:
            alignment_summary.append({
                "case_id": row["case_id"],
                "official_Q": row["official_Q"],
                "energy_lag_samples": row["energy_lag_samples"],
                "energy_lag_Q": row["energy_lag_Q"],
                "optimistic_lag_samples": row["optimistic_lag_samples"],
                "optimistic_Q": row["optimistic_Q"],
                "energy_gain": row["energy_lag_Q"] - row["official_Q"],
                "optimistic_gain": row["optimistic_Q"] - row["official_Q"],
            })
        return {"grid": table, "alignment": alignment_summary}

    summary = aggregate()
    write_json(output / "tables" / "summary.json", summary)

    def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                writer.writerow({field: row.get(field) for field in fields})

    grid_flat = []
    for row in grid_rows:
        for point in row["points"]:
            grid_flat.append({
                "case_id": row["case_id"], "dyad_index": row["dyad_index"],
                "separation_deg": row["separation_deg"], "side": row["side"],
                "UNPROC": row["UNPROC"], "scale": point["scale"],
                "nominal_ms": point["nominal_ms"],
                "delay_samples": point["delay_samples"],
                "effective_ms": point["effective_ms"], "Q": point["Q"],
                "benefit_vs_unproc": point["benefit_vs_unproc"],
                "reused_from": point["reused_from"], "peak": point["peak"],
                "rms_dbfs": point["rms_dbfs"], "peak_dbfs": point["peak_dbfs"],
                "fraction_abs_ge_1": point["fraction_abs_ge_1"],
            })
    write_csv(output / "tables" / "grid.csv", grid_flat,
              ["case_id", "dyad_index", "separation_deg", "side", "UNPROC",
               "scale", "nominal_ms", "delay_samples", "effective_ms", "Q",
               "benefit_vs_unproc", "reused_from", "peak", "rms_dbfs",
               "peak_dbfs", "fraction_abs_ge_1"])

    summary_flat = []
    for row in summary["grid"]:
        summary_flat.append({
            "scale": row["scale"], "delay_samples": row["delay_samples"],
            "effective_ms": row["effective_ms"], "Q_mean": row["Q_mean"],
            "benefit_mean": row["benefit_mean"], "benefit_min": row["benefit_min"],
            "benefit_max": row["benefit_max"],
            "fraction_positive": row["fraction_positive"],
            "dyad_1": row["dyad_benefit_mean"].get(1),
            "dyad_2": row["dyad_benefit_mean"].get(2),
            "dyad_3": row["dyad_benefit_mean"].get(3),
            "consistent_positive_3_dyads": row["consistent_positive_3_dyads"],
            "max_peak": row["max_peak"],
            "max_clip_fraction": row["max_clip_fraction"],
            "mean_rms_dbfs": row["mean_rms_dbfs"],
        })
    write_csv(output / "tables" / "grid_summary.csv", summary_flat,
              ["scale", "delay_samples", "effective_ms", "Q_mean", "benefit_mean",
               "benefit_min", "benefit_max", "fraction_positive", "dyad_1",
               "dyad_2", "dyad_3", "consistent_positive_3_dyads", "max_peak",
               "max_clip_fraction", "mean_rms_dbfs"])

    align_flat = []
    for row in alignment_rows:
        for lag in row["lags"]:
            align_flat.append({
                "case_id": row["case_id"], "dyad_index": row["dyad_index"],
                "official_Q": row["official_Q"],
                "lag_samples": lag["lag_samples"],
                "Q_ref_shift": lag["Q_ref_shift"],
                "Q_both_shift": lag["Q_both_shift"],
            })
    write_csv(output / "tables" / "alignment.csv", align_flat,
              ["case_id", "dyad_index", "official_Q", "lag_samples",
               "Q_ref_shift", "Q_both_shift"])

    wall_elapsed = perf_counter() - wall_started
    call_times = [entry["seconds"] for entry in timings]
    timing = {
        "started_utc": started_utc.isoformat(),
        "ended_utc": datetime.now(timezone.utc).isoformat(),
        "wall_seconds": wall_elapsed,
        "mbstoi_calls": len(call_times),
        "mbstoi_seconds_total": float(np.sum(call_times)),
        "mbstoi_seconds_mean": float(np.mean(call_times)) if call_times else None,
        "mbstoi_seconds_p95": float(np.percentile(call_times, 95)) if call_times else None,
        "max_seconds": args.max_seconds,
        "reuse_points": reuse_points,
    }
    write_json(output / "timing.json", timing)

    print(f"gain x delay complete: {wall_elapsed:.1f}s, {len(call_times)} MBSTOI calls")
    print(f"reused points: {reuse_points}; output: {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--diag001", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-seconds", type=int, default=1150)
    args = parser.parse_args()
    main(args)
