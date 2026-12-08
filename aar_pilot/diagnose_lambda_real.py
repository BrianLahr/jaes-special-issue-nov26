"""Reinforcement scale (lambda) x real separators (diagnostic-003, read-only).

Recomposes the frozen delivered streams of a causal AAR run as
    y = x + lambda * sum_i (g_i - 1) * s_hat_i
and the matching oracle, gated-oracle and estimate-only controls. It never
runs a separator, never changes the official MBSTOI, and never opens the test
split. Pre-registration: runs/diagnostic-003/ANALYSIS.md.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

for _variable in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[_variable] = "1"

import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aar_pilot import mbstoi_select  # noqa: E402
from aar_pilot.diagnostics import gate_from_blocks, levels, shift  # noqa: E402

EXPECTED_MANIFESTS = {
    192: "de3d7abc58bcb934dc762a608d856213aad1bd2a8c8b9cd68d9b9a0fd0e27fee",
    768: "a03c57856019e5e1600c3ea80c90debe19b486be17391a693ac5b71f0eb998c3",
}
LAMBDAS = (0.5, 1.0, 1.5, 2.0, 3.0, 4.0)
METHODS = ("MASK", "AUXIVA")
LEVEL_CASES = ("p090-p091_-060", "p092-p093_-060", "p094-p095_-060")
LEVEL_FACTORS = (0.5, 2.0)
LEVEL_LAMBDA = 2.0
TOLERANCE = 1e-12


# ---------------------------------------------------------------- composition
def compose(direct: np.ndarray, streams: np.ndarray, gains: tuple[float, float],
            scale: float, gate: np.ndarray | None = None) -> np.ndarray:
    """direct + scale * gate * reinforcement; scale=inf drops the direct path.

    Terms are summed left to right exactly like ``evaluation.reinforce`` and
    ``diagnostics.gated_oracle`` so that scale=1 reproduces them bit for bit.
    """
    if streams.ndim != 3 or streams.shape[1:] != (2, 2) or direct.shape != streams[:, 0].shape:
        raise ValueError("direct and streams differ in shape")
    if gate is not None and gate.shape != (len(direct),):
        raise ValueError("gate must match the direct signal length")
    terms = []
    for index in range(2):
        coefficient = gains[index] - 1.0
        terms.append(coefficient * streams[:, index] if gate is None
                     else coefficient * gate[:, None] * streams[:, index])
    if np.isinf(scale):
        return terms[0] + terms[1]
    if scale < 0:
        raise ValueError("scale must be non-negative")
    output = direct
    for term in terms:
        output = output + (term if scale == 1.0 else scale * term)
    return output


def condition_waveform(data: dict, condition: str, scale: float) -> np.ndarray:
    clean = np.stack((data["a"], data["b"]), axis=1)
    delay = data["delay"]
    if condition == "ORACLE0":
        return compose(data["direct"], clean, data["gains"], scale)
    if condition == "ORACLE_D":
        return compose(data["direct"], shift(clean, delay), data["gains"], scale)
    if condition == "ORACLE_D_GATED":
        return compose(data["direct"], shift(clean, delay), data["gains"], scale, data["gate"])
    if condition in METHODS:
        return compose(data["direct"], data["estimates"][condition], data["gains"], scale)
    raise ValueError(f"unknown condition {condition}")


def plan(case_ids: list[str], with_oracle0: bool, with_level: bool,
         lambdas: tuple[float, ...] = LAMBDAS) -> list[dict]:
    """Every (case, condition, lambda, level factor) score of one job."""
    items = []
    for case_id in case_ids:
        conditions = ["ORACLE_D", "ORACLE_D_GATED", *METHODS] + (["ORACLE0"] if with_oracle0 else [])
        for condition in conditions:
            for scale in lambdas:
                items.append(dict(case_id=case_id, condition=condition, scale=scale, factor=1.0))
        for condition in ("ORACLE_D", *METHODS):
            items.append(dict(case_id=case_id, condition=condition, scale=float("inf"), factor=1.0))
        if with_level and case_id in LEVEL_CASES:
            for factor in LEVEL_FACTORS:
                items.append(dict(case_id=case_id, condition="AUXIVA", scale=LEVEL_LAMBDA,
                                  factor=factor))
    return items


def reuse_checks(results: list[dict], records: dict, delay: int,
                 gated_001: dict | None) -> list[dict]:
    """Lambda=1 must reproduce frozen scores exactly (control C1)."""
    checks = []
    for row in results:
        if row["scale"] != 1.0 or row["factor"] != 1.0:
            continue
        scores = records[row["case_id"]]["scores"]
        expected = None
        source = None
        if row["condition"] == "ORACLE_D":
            expected, source = scores[f"ORACLE_D_{delay}"], f"record ORACLE_D_{delay}"
        elif row["condition"] in METHODS:
            expected, source = scores[row["condition"]], f"record {row['condition']}"
        elif row["condition"] == "ORACLE0":
            expected, source = scores["ORACLE0"], "record ORACLE0"
        elif row["condition"] == "ORACLE_D_GATED" and gated_001 is not None:
            expected = gated_001.get(row["case_id"])
            source = "diagnostic-001 Q_gated AUXIVA"
        if expected is None:
            continue
        difference = abs(float(row["Q"]) - float(expected))
        checks.append(dict(case_id=row["case_id"], condition=row["condition"], source=source,
                           expected=float(expected), recomputed=float(row["Q"]),
                           abs_difference=difference, ok=difference <= TOLERANCE))
    return checks


# ------------------------------------------------------------------- loading
_PARENT: Path | None = None
_RUN: Path | None = None
_CACHE: dict[str, dict] = {}


def _init_worker(parent: str, run: str) -> None:
    global _PARENT, _RUN
    _PARENT, _RUN = Path(parent), Path(run)
    sys.path.insert(0, str(_PARENT / "src"))


def load_case(run: Path, case: dict) -> dict:
    from aar_pilot.run import checked_audio, read

    case_id = case["case_id"]
    record = read(run / "records" / f"{case_id}.json")
    if record["status"] != "valid":
        raise ValueError(f"invalid frozen record: {case_id}")
    scene = run / "scenes" / case_id
    a = checked_audio(scene / "source_A.wav", record["references_sha256"]["source_A"])
    b = checked_audio(scene / "source_B.wav", record["references_sha256"]["source_B"])
    direct = checked_audio(scene / "mixture.wav", record["input_sha256"])
    if not np.array_equal(a + b, direct):
        raise ValueError(f"source images do not reconstruct the direct mixture: {case_id}")
    delays = {int(record["methods"][m]["delay_samples"]) for m in METHODS}
    if len(delays) != 1:
        raise ValueError(f"methods disagree on delay: {case_id}")
    estimates = {}
    for method in METHODS:
        hashes = record["methods"][method]["source_images_sha256"]
        estimates[method] = np.stack(
            [checked_audio(scene / method / name, hashes[name])
             for name in ("estimate_A.wav", "estimate_B.wav")], axis=1)
    timeline = read(scene / "AUXIVA" / "timeline.json")
    gate = gate_from_blocks(timeline["blocks"], len(a))
    return dict(a=a, b=b, direct=direct, estimates=estimates, gate=gate,
                delay=delays.pop(), gains=tuple(float(x) for x in case["gains"]),
                gate_fraction=float(gate.mean()), record=record)


def _score_item(item: dict, case: dict) -> dict:
    from aar_pilot.run import score

    key = item["case_id"]
    if key not in _CACHE:
        _CACHE.clear()
        _CACHE[key] = load_case(_RUN, case)
    data = _CACHE[key]
    waveform = item["factor"] * condition_waveform(data, item["condition"], item["scale"])
    started = perf_counter()
    value = score(data["a"], waveform)
    return item | dict(Q=float(value), seconds=perf_counter() - started, **levels(waveform),
                       pid=os.getpid())


# ---------------------------------------------------------------------- main
def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, allow_nan=False,
                               default=lambda x: "inf" if x == float("inf") else str(x)) + "\n",
                    encoding="utf-8")


def _jsonable(row: dict) -> dict:
    return {k: ("inf" if isinstance(v, float) and np.isinf(v) else v) for k, v in row.items()}


def main(args: argparse.Namespace) -> None:
    from aar_pilot.run import PARENT_SHA, checksum, read, revision, verify_parent

    mbstoi_select.select(getattr(args, "mbstoi", "reference"))

    verify_parent(args.parent)
    run = args.run.resolve()
    manifest_hash = checksum(run / "manifest.json")
    pooled = "scene_pool_sha256" in read(run / "manifest.json")
    # diagnostic-011 pool runs have their own frozen hash, given on the command line.
    expected = args.manifest_sha256 if pooled else EXPECTED_MANIFESTS.get(args.delay, args.manifest_sha256)
    if not pooled and args.delay in EXPECTED_MANIFESTS and args.manifest_sha256 not in (None, expected):
        raise ValueError("--manifest-sha256 disagrees with the frozen manifest for this delay")
    if expected is None or manifest_hash != expected:
        raise ValueError(f"unexpected frozen manifest for D={args.delay}: {manifest_hash}")
    manifest = read(run / "manifest.json")
    if pooled and args.with_level:
        raise ValueError("--with-level uses the original validation cases only")
    if manifest["split"] not in ("validation", "extra") or len(manifest["cases"]) != 18:
        raise ValueError("expected a frozen 18-case validation or extra (diagnostic-011) grid")
    cases = {case["case_id"]: case for case in manifest["cases"]}
    records = {cid: read(run / "records" / f"{cid}.json") for cid in cases}

    gated_001 = None
    if args.diag001 is not None:
        gated_001 = {row["case_id"]: row["Q_gated"]
                     for row in read(args.diag001 / "tables" / "gated.json")["rows"]
                     if row["method"] == "AUXIVA" and int(row["delay_samples"]) == args.delay}

    lambdas = tuple(args.lambdas) if args.lambdas else LAMBDAS
    items = plan(sorted(cases), args.with_oracle0, args.with_level, lambdas)

    # Measure one call before committing the budget.
    sys.path.insert(0, str(args.parent / "src"))
    _init_worker(str(args.parent), str(run))
    probe = _score_item(items[0], cases[items[0]["case_id"]])
    projected = len(items) * probe["seconds"] * 1.15 / args.workers + 60.0
    print(f"items={len(items)} probe_s={probe['seconds']:.3f} workers={args.workers} "
          f"projected_s={projected:.0f} max_s={args.max_seconds}", flush=True)
    if projected > args.max_seconds:
        raise SystemExit(f"projected {projected:.0f}s exceeds --max-seconds {args.max_seconds}")

    output = args.output.resolve() / f"D{args.delay}"
    output.mkdir(parents=True, exist_ok=False)
    from importlib import import_module
    mbstoi_impl = import_module("clarity.evaluator.mbstoi.mbstoi")
    started_utc = datetime.now(timezone.utc)
    write_json(output / "manifest.json", dict(
        kind="causal_aar_lambda_real", created_utc=started_utc.isoformat(),
        run=str(run), run_manifest_sha256=manifest_hash, run_revision=manifest["revision"],
        delay_samples=args.delay, parent_sha=PARENT_SHA, code_revision=revision(ROOT),
        pyclarity_version=version("pyclarity"), mbstoi_sha256=checksum(Path(mbstoi_impl.__file__)),
        **mbstoi_select.info(),
        lambdas=list(lambdas), methods=list(METHODS), with_oracle0=args.with_oracle0,
        level_control=dict(cases=list(LEVEL_CASES), factors=list(LEVEL_FACTORS),
                           scale=LEVEL_LAMBDA) if args.with_level else None,
        gate_source="AUXIVA timeline used_for_reinforcement",
        n_items=len(items), workers=args.workers, probe_seconds=probe["seconds"],
        projected_seconds=projected, max_seconds=args.max_seconds,
        scope="validation only; no separator rerun; no test split; reference lag 0"))

    wall = perf_counter()
    results = [probe]
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init_worker,
                             initargs=(str(args.parent), str(run))) as pool:
        ordered = sorted(items[1:], key=lambda it: it["case_id"])
        futures = [pool.submit(_score_item, item, cases[item["case_id"]]) for item in ordered]
        for done, future in enumerate(futures, 1):
            results.append(future.result())
            if done % 50 == 0:
                print(f"{done + 1}/{len(items)} scored; elapsed_s={perf_counter() - wall:.0f}",
                      flush=True)

    gate_info = {}
    for case_id, case in cases.items():
        data = load_case(run, case)
        gate_info[case_id] = dict(gate_fraction=data["gate_fraction"],
                                  first_gate_sample=int(np.argmax(data["gate"])) if data["gate"].any() else None,
                                  delay_samples=data["delay"])
        if data["delay"] != args.delay:
            raise ValueError(f"record delay {data['delay']} != --delay {args.delay}")

    for row in results:
        case = cases[row["case_id"]]
        row.update(dyad_index=case["dyad_index"], separation_deg=case["separation_deg"],
                   side=case["side"], UNPROC=float(records[row["case_id"]]["scores"]["UNPROC"]),
                   delay_samples=args.delay)
        row["B"] = row["Q"] - row["UNPROC"]
    results.sort(key=lambda r: (r["case_id"], r["condition"], r["factor"], r["scale"]))
    checks = reuse_checks(results, records, args.delay, gated_001)

    write_json(output / "scores.json", dict(rows=[_jsonable(r) for r in results]))
    write_json(output / "reuse_checks.json", dict(tolerance=TOLERANCE, checks=checks,
                                                  all_ok=all(c["ok"] for c in checks)))
    write_json(output / "gate.json", gate_info)
    seconds = [r["seconds"] for r in results]
    write_json(output / "timing.json", dict(
        started_utc=started_utc.isoformat(), ended_utc=datetime.now(timezone.utc).isoformat(),
        wall_seconds=perf_counter() - wall, mbstoi_calls=len(seconds),
        mbstoi_seconds_mean=float(np.mean(seconds)),
        mbstoi_seconds_p95=float(np.percentile(seconds, 95)), workers=args.workers))
    bad = [c for c in checks if not c["ok"]]
    print(f"lambda x real complete: D={args.delay}, {len(results)} calls, "
          f"{len(checks)} reuse checks, {len(bad)} mismatches", flush=True)
    if bad:
        raise SystemExit(f"control C1 failed: {bad[:3]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--delay", type=int, choices=(96, *sorted(EXPECTED_MANIFESTS)), required=True)
    parser.add_argument("--manifest-sha256",
                        help="required for delays without a frozen hash in EXPECTED_MANIFESTS")
    parser.add_argument("--diag001", type=Path)
    parser.add_argument("--with-oracle0", action="store_true")
    parser.add_argument("--with-level", action="store_true")
    parser.add_argument("--lambdas", type=float, nargs="+", help="subset of the lambda grid")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--max-seconds", type=int, required=True)
    mbstoi_select.add_argument(parser)
    main(parser.parse_args())
