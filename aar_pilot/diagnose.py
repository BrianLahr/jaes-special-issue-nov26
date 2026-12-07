"""Run the approved read-only diagnostic extension on frozen pilot audio.

It never runs a separator, never changes the official metric, and never opens the
test split. It reads the frozen validation run, recomposes already-materialized
images, and writes JSON/CSV for local plotting.
"""
from __future__ import annotations

import argparse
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
    decomposition,
    gate_from_blocks,
    gated_oracle,
    ms_to_samples,
    oracle,
    shift,
)
from aar_pilot.run import PARENT_SHA, checksum, read, revision, score, verify_parent  # noqa: E402

EXPECTED_MANIFEST = "a03c57856019e5e1600c3ea80c90debe19b486be17391a693ac5b71f0eb998c3"
METHODS = ("MASK", "AUXIVA")
NOMINAL_DELAYS_MS = (0.0, 0.5, 1.0, 2.0, 3.0, 4.0, 5.8, 8.0, 11.61, 17.415)


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")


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


def active_intervals(blocks: list[dict], n_samples: int) -> list[list[int]]:
    intervals: list[list[int]] = []
    for block in blocks:
        if not block.get("used_for_reinforcement"):
            continue
        start = max(0, int(block["emission_start"]))
        stop = min(n_samples, int(block["emission_stop_exclusive"]))
        if start >= stop:
            continue
        if intervals and intervals[-1][1] == start:
            intervals[-1][1] = stop
        else:
            intervals.append([start, stop])
    return intervals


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
    if manifest["mbstoi_gridcoarseness"] != 1 or manifest["rate_hz"] != 44100:
        raise ValueError("unexpected metric grid or sample rate")

    cases = {case["case_id"]: case for case in manifest["cases"]}
    sweep_cases = sorted(
        (case for case in manifest["cases"]
         if case["separation_deg"] == args.sweep_degrees),
        key=lambda case: case["case_id"],
    )
    if len(sweep_cases) != 6:
        raise ValueError("expected six balanced sweep cases (3 dyads x 2 sides)")
    sweep_ids = {case["case_id"] for case in sweep_cases}
    remaining_cases = sorted(
        (case for case in manifest["cases"] if case["case_id"] not in sweep_ids),
        key=lambda case: case["case_id"],
    )

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    (output / "controls").mkdir()
    (output / "gated").mkdir()
    (output / "sweep").mkdir()
    (output / "tables").mkdir()

    cache_001 = args.cache_001.resolve() if args.cache_001 else None
    started_utc = datetime.now(timezone.utc)
    wall_started = perf_counter()
    timings: list[dict] = []

    from importlib import import_module

    mbstoi_impl = import_module("clarity.evaluator.mbstoi.mbstoi")
    mbstoi_utils = import_module("clarity.evaluator.mbstoi.mbstoi_utils")

    diagnostic_manifest = {
        "kind": "causal_aar_diagnostics",
        "created_utc": started_utc.isoformat(),
        "run": str(run),
        "run_manifest_sha256": manifest_hash,
        "run_revision": manifest["revision"],
        "run_schedule": manifest.get("schedule"),
        "parent_sha": PARENT_SHA,
        "code_revision": revision(ROOT),
        "sample_rate_hz": manifest["rate_hz"],
        "mbstoi_gridcoarseness": manifest["mbstoi_gridcoarseness"],
        "pyclarity_version": version("pyclarity"),
        "mbstoi_sha256": checksum(Path(mbstoi_impl.__file__)),
        "mbstoi_utils_sha256": checksum(Path(mbstoi_utils.__file__)),
        "nominal_delays_ms": list(NOMINAL_DELAYS_MS),
        "nominal_delays_samples": {
            str(value): ms_to_samples(value, manifest["rate_hz"])
            for value in NOMINAL_DELAYS_MS
        },
        "sweep_degrees": args.sweep_degrees,
        "sweep_cases": sorted(sweep_ids),
        "remaining_cases": [case["case_id"] for case in remaining_cases],
        "max_seconds": args.max_seconds,
        "scope": "validation only; no test split; no separator rerun",
    }
    write_json(output / "manifest.json", diagnostic_manifest)

    def load_case(case: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
        case_id = case["case_id"]
        record = read(run / "records" / f"{case_id}.json")
        if record["status"] != "valid":
            raise ValueError(f"invalid frozen record: {case_id}")
        scene = run / "scenes" / case_id
        a = load_audio(scene / "source_A.wav", record["references_sha256"]["source_A"])
        b = load_audio(scene / "source_B.wav", record["references_sha256"]["source_B"])
        direct = load_audio(scene / "mixture.wav", record["input_sha256"])
        if not np.array_equal(a + b, direct):
            raise ValueError(f"source images do not reconstruct direct scene: {case_id}")
        return a, b, direct, record

    def case_meta(case: dict) -> dict:
        return {"case_id": case["case_id"], "dyad_index": case["dyad_index"],
                "separation_deg": case["separation_deg"], "side": case["side"],
                "gains": [float(x) for x in case["gains"]]}

    # 1. Integrity controls and one-scene parity with the official composition.
    control_rows: list[dict] = []
    parity: dict | None = None
    for case in sweep_cases:
        a, b, direct, record = load_case(case)
        case_id = case["case_id"]
        gains = tuple(float(x) for x in case["gains"])
        delay = record["methods"]["MASK"]["delay_samples"]
        if record["methods"]["AUXIVA"]["delay_samples"] != delay:
            raise ValueError("methods do not share the frozen delay")
        unproc = record["scores"]["UNPROC"]
        controls = {
            "self_reference": timed_score(f"{case_id}/self", a, a, timings),
            "global_delay_uncompensated": timed_score(
                f"{case_id}/global_uncomp", a, shift(a, delay), timings),
            "global_delay_compensated": timed_score(
                f"{case_id}/global_comp", shift(a, delay), shift(a, delay), timings),
            "unit_gain_direct": timed_score(
                f"{case_id}/unit_direct", a, direct, timings),
            "target_echo_unit": timed_score(
                f"{case_id}/echo_unit", a, a + shift(a, delay), timings),
            "target_echo_weighted": timed_score(
                f"{case_id}/echo_weighted", a,
                a + (gains[0] - 1.0) * shift(a, delay), timings),
            "target_plus_interferer_echo": timed_score(
                f"{case_id}/target_plus_interferer", a,
                direct + (gains[0] - 1.0) * shift(a, delay), timings),
            "oracle0_no_b_reinforcement": timed_score(
                f"{case_id}/oracle0_no_b", a, direct + (gains[0] - 1.0) * a, timings),
            "oracle0": record["scores"]["ORACLE0"],
            "oracle_d": record["scores"][f"ORACLE_D_{delay}"],
            "unproc": unproc,
        }
        controls["unit_gain_matches_unproc"] = bool(
            np.isclose(controls["unit_gain_direct"], unproc, rtol=0, atol=1e-12))
        payload = case_meta(case) | {
            "delay_samples": delay,
            "gain_a_linear": gains[0],
            "gain_b_linear": gains[1],
            "gain_a_db": float(20.0 * np.log10(gains[0])),
            "gain_b_db": float(20.0 * np.log10(gains[1])),
            "reinforcement_a_linear": gains[0] - 1.0,
            "reinforcement_b_linear": gains[1] - 1.0,
            "reinforcement_a_db": float(20.0 * np.log10(gains[0] - 1.0)),
            "reinforcement_b_db": float(20.0 * np.log10(gains[1] - 1.0)),
            "controls": controls,
        }
        write_json(output / "controls" / f"{case_id}.json", payload)
        control_rows.append(payload)

        if parity is None:
            scene = run / "scenes" / case_id
            mask = load_audio(scene / "MASK" / "output.wav", record["audio_sha256"]["MASK"])
            auxiva = load_audio(scene / "AUXIVA" / "output.wav",
                                record["audio_sha256"]["AUXIVA"])
            parity = case_meta(case) | {
                "delay_samples": delay,
                "UNPROC": {"record": record["scores"]["UNPROC"],
                           "recomputed": controls["unit_gain_direct"]},
                "ORACLE0": {"record": record["scores"]["ORACLE0"],
                            "recomputed": timed_score(
                                f"{case_id}/parity_oracle0", a,
                                oracle(direct, a, b, gains, 0), timings)},
                "ORACLE_D": {"record": record["scores"][f"ORACLE_D_{delay}"],
                             "recomputed": timed_score(
                                 f"{case_id}/parity_oracle_d", a,
                                 oracle(direct, a, b, gains, delay), timings)},
                "MASK": {"record": record["scores"]["MASK"],
                         "recomputed": timed_score(
                             f"{case_id}/parity_mask", a, mask, timings)},
                "AUXIVA": {"record": record["scores"]["AUXIVA"],
                           "recomputed": timed_score(
                               f"{case_id}/parity_auxiva", a, auxiva, timings)},
            }
            parity["max_abs_error"] = float(max(
                abs(value["record"] - value["recomputed"])
                for value in parity.values() if isinstance(value, dict)
            ))
            write_json(output / "parity.json", parity)

    # 2. Perfect separation gated exactly like each delivered method.
    gated_rows: list[dict] = []
    for case in manifest["cases"]:
        a, b, direct, record = load_case(case)
        case_id = case["case_id"]
        gains = tuple(float(x) for x in case["gains"])
        delay = record["methods"]["MASK"]["delay_samples"]
        for method in METHODS:
            timeline = read(run / "scenes" / case_id / method / "timeline.json")
            gate = gate_from_blocks(timeline["blocks"], len(a))
            intervals = active_intervals(timeline["blocks"], len(a))
            q_gated = timed_score(f"{case_id}/{method}/gated", a,
                                  gated_oracle(direct, a, b, gains, delay, gate), timings)
            q_oracle_d = record["scores"][f"ORACLE_D_{delay}"]
            q_proc = record["scores"][method]
            split = decomposition(q_oracle_d, q_gated, q_proc)
            payload = case_meta(case) | {
                "method": method,
                "delay_samples": delay,
                "gain_a_linear": gains[0],
                "gain_b_linear": gains[1],
                "Q_oracle_d": q_oracle_d,
                "Q_gated": q_gated,
                "Q_proc": q_proc,
                "gate_fraction": float(gate.mean()),
                "fallback_fraction": float(1.0 - gate.mean()),
                "first_active_sample": intervals[0][0] if intervals else None,
                "last_active_stop": intervals[-1][1] if intervals else None,
                "n_active_intervals": len(intervals),
                **split,
            }
            write_json(output / "gated" / f"{case_id}__{method}.json", payload)
            gated_rows.append(payload)

    write_json(output / "tables" / "controls.json", {"rows": control_rows})
    write_json(output / "tables" / "gated.json", {"rows": gated_rows})

    # 3. Delay sweep on the six balanced 60-degree cases.
    def run_sweep(case: dict) -> dict:
        a, b, direct, record = load_case(case)
        case_id = case["case_id"]
        gains = tuple(float(x) for x in case["gains"])
        unproc = record["scores"]["UNPROC"]
        points = []
        for nominal_ms in NOMINAL_DELAYS_MS:
            delay = ms_to_samples(nominal_ms, manifest["rate_hz"])
            reused = None
            if delay == 0:
                value = record["scores"]["ORACLE0"]
                reused = "frozen ORACLE0"
            elif delay == 768:
                value = record["scores"]["ORACLE_D_768"]
                reused = "frozen ORACLE_D_768"
            elif delay == 512 and cache_001 is not None:
                prior_path = cache_001 / "records" / f"{case_id}.json"
                if prior_path.is_file():
                    prior = read(prior_path)
                    if prior["status"] != "valid":
                        raise ValueError(f"invalid earlier record: {case_id}")
                    if prior["references_sha256"] != record["references_sha256"]:
                        raise ValueError(f"earlier source images differ: {case_id}")
                    value = prior["scores"]["ORACLE_D_512"]
                    reused = "validation-001 ORACLE_D_512"
            if reused is None:
                value = timed_score(
                    f"{case_id}/sweep_{delay}", a,
                    oracle(direct, a, b, gains, delay), timings)
            points.append({
                "nominal_ms": nominal_ms,
                "delay_samples": delay,
                "effective_ms": 1000.0 * delay / manifest["rate_hz"],
                "Q": value,
                "benefit_vs_unproc": value - unproc,
                "reused_from": reused,
            })
        payload = case_meta(case) | {
            "delay_samples": record["methods"]["MASK"]["delay_samples"],
            "UNPROC": unproc,
            "points": points,
        }
        write_json(output / "sweep" / f"{case_id}.json", payload)
        return payload

    sweep_rows = [run_sweep(case) for case in sweep_cases]
    write_json(output / "tables" / "sweep.json", {"rows": sweep_rows})

    # Budget decision: extend to the remaining 12 cases only if the measured
    # cost leaves a safe margin under the hard remote budget.
    elapsed = perf_counter() - wall_started
    call_times = [entry["seconds"] for entry in timings]
    mean_call = float(np.mean(call_times)) if call_times else float("nan")
    new_points = sum(1 for nominal in NOMINAL_DELAYS_MS
                     if ms_to_samples(nominal, manifest["rate_hz"]) not in (0, 512, 768))
    extra_calls = len(remaining_cases) * new_points
    remaining = args.max_seconds - elapsed
    estimated_extra = extra_calls * mean_call * 1.10 + 30.0
    extend = bool(estimated_extra <= remaining)
    sweep_scope = "six balanced 60-degree cases"
    if extend:
        sweep_rows.extend(run_sweep(case) for case in remaining_cases)
        write_json(output / "tables" / "sweep.json", {"rows": sweep_rows})
        sweep_scope = "all 18 validation cases"

    wall_elapsed = perf_counter() - wall_started
    timing = {
        "started_utc": started_utc.isoformat(),
        "ended_utc": datetime.now(timezone.utc).isoformat(),
        "wall_seconds": wall_elapsed,
        "mbstoi_calls": len(call_times),
        "mbstoi_seconds_total": float(np.sum(call_times)),
        "mbstoi_seconds_mean": mean_call,
        "mbstoi_seconds_p95": float(np.percentile(call_times, 95)) if call_times else None,
        "max_seconds": args.max_seconds,
        "remaining_seconds_before_decision": remaining,
        "new_points_per_case": new_points,
        "extra_calls_for_all_18": extra_calls,
        "estimated_extra_seconds": estimated_extra,
        "extended_to_all_18": extend,
        "sweep_scope": sweep_scope,
        "decision": ("extended" if extend else
                     "not extended: measured extrapolation leaves insufficient margin"),
    }
    write_json(output / "timing.json", timing)

    # Long tables for local plotting.
    import csv

    def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                writer.writerow({field: row.get(field) for field in fields})

    write_csv(output / "tables" / "gated.csv", gated_rows,
              ["case_id", "dyad_index", "separation_deg", "side", "method",
               "delay_samples", "Q_oracle_d", "Q_gated", "Q_proc", "L_gate",
               "L_est", "L_residual", "closure_error", "gate_fraction",
               "fallback_fraction", "first_active_sample", "last_active_stop",
               "n_active_intervals", "gain_a_linear", "gain_b_linear"])
    sweep_flat = []
    for row in sweep_rows:
        for point in row["points"]:
            sweep_flat.append({
                "case_id": row["case_id"], "dyad_index": row["dyad_index"],
                "separation_deg": row["separation_deg"], "side": row["side"],
                "UNPROC": row["UNPROC"], "nominal_ms": point["nominal_ms"],
                "delay_samples": point["delay_samples"],
                "effective_ms": point["effective_ms"], "Q": point["Q"],
                "benefit_vs_unproc": point["benefit_vs_unproc"],
                "reused_from": point["reused_from"],
            })
    write_csv(output / "tables" / "sweep.csv", sweep_flat,
              ["case_id", "dyad_index", "separation_deg", "side", "UNPROC",
               "nominal_ms", "delay_samples", "effective_ms", "Q",
               "benefit_vs_unproc", "reused_from"])
    control_flat = []
    for row in control_rows:
        for name, value in row["controls"].items():
            if isinstance(value, dict):
                continue
            control_flat.append({
                "case_id": row["case_id"], "dyad_index": row["dyad_index"],
                "separation_deg": row["separation_deg"], "side": row["side"],
                "control": name, "value": value,
            })
    write_csv(output / "tables" / "controls.csv", control_flat,
              ["case_id", "dyad_index", "separation_deg", "side", "control", "value"])

    print(f"diagnostics complete: {wall_elapsed:.1f}s, {len(call_times)} MBSTOI calls")
    print(f"sweep scope: {sweep_scope}")
    print(f"output: {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache-001", type=Path)
    parser.add_argument("--max-seconds", type=int, default=900)
    parser.add_argument("--sweep-degrees", type=int, default=60)
    args = parser.parse_args()
    main(args)
