"""Oracle tolerance surface over latency, attention gain and leakage (diagnostic-006/007).

Read-only with respect to separators: it recomposes the frozen clean source images
of a validation run as
    y = x + (g_A - 1) * s_hat_A + (g_B - 1) * s_hat_B,
    s_hat_A = D_d(x_A + kappa x_B),  s_hat_B = D_d(x_B + kappa x_A),  kappa = 10^(-L/20),
which is the leakage convention of the parent benchmark (``aar_benchmark.oracles``).
Gains follow the parent's Gaussian attention law with a varied maximum gain; at the
frozen 10 dB they equal the manifest gains bit for bit. "Only reinforcement" drops the
direct path. The official MBSTOI is unchanged and the reference is the clean target at
lag 0. Pre-registration: runs/diagnostic-006/PREREGISTRATION.md.
"""
from __future__ import annotations

import argparse
import json
import math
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

from aar_pilot.diagnose_lambda_real import compose, write_json, _jsonable  # noqa: E402
from aar_pilot import mbstoi_select  # noqa: E402
from aar_pilot.diagnostics import levels, shift  # noqa: E402

INF = math.inf
FROZEN_GAIN_DB = 10.0
BLOCKS = {
    # diagnostic-006: latency x maximum attention gain, perfect separation
    "surface": dict(delays=(0, 32, 64, 96, 128, 192, 256, 384, 512, 768),
                    gains_db=(6.0, 8.0, 10.0, 12.5, 14.5, 17.5, 20.0), leaks_db=(INF,),
                    only_gains_db=(10.0, 14.5)),
    # diagnostic-007: latency x nominal symmetric leakage at two gains
    "leakage": dict(delays=(0, 96, 192, 384, 768), gains_db=(10.0, 14.5),
                    leaks_db=(INF, 30.0, 20.0, 10.0, 5.0), only_gains_db=()),
}
# Frozen scores that the unit-gain, no-leakage oracle must reproduce (control C1).
REFERENCE_SCORES = {
    96: ("runs/diagnostic-004/D96/scores.json", "ORACLE_D"),
    192: ("runs/diagnostic-003/D192/scores.json", "ORACLE_D"),
    768: ("runs/diagnostic-003/D768/scores.json", "ORACLE_D"),
    0: ("runs/diagnostic-004/D96/scores.json", "ORACLE0"),
}
TOLERANCE = 1e-12


def case_gains(case: dict, gain_db: float) -> tuple[float, float]:
    """Parent Gaussian attention law at the case geometry with a given maximum gain."""
    from aar_benchmark.attention import gaussian_attention_gain

    return tuple(gaussian_attention_gain(source["azimuth_deg"], case["yaw_deg"], case["sigma_deg"],
                                         gain_db)[2] for source in case["head_relative_sources"])


def oracle_streams(a: np.ndarray, b: np.ndarray, delay: int, leak_db: float) -> np.ndarray:
    """Delayed oracle estimates with symmetric nominal leakage (parent convention)."""
    if leak_db == INF:
        est_a, est_b = a, b
    else:
        if leak_db < 0:
            raise ValueError("leakage SDR must be non-negative or inf")
        kappa = 10.0 ** (-leak_db / 20.0)
        est_a, est_b = a + kappa * b, b + kappa * a
    return np.stack((shift(est_a, delay), shift(est_b, delay)), axis=1)


def waveform(data: dict, item: dict) -> np.ndarray:
    streams = oracle_streams(data["a"], data["b"], item["delay"], item["leak_db"])
    scale = INF if item["only"] else 1.0
    return compose(data["direct"], streams, data["gains"][item["gain_db"]], scale)


def plan(case_ids: list[str], block: str) -> list[dict]:
    spec = BLOCKS[block]
    items = []
    for case_id in case_ids:
        for delay in spec["delays"]:
            for gain_db in spec["gains_db"]:
                for leak_db in spec["leaks_db"]:
                    items.append(dict(case_id=case_id, block=block, delay=delay, gain_db=gain_db,
                                      leak_db=leak_db, only=False))
            for gain_db in spec["only_gains_db"]:
                items.append(dict(case_id=case_id, block=block, delay=delay, gain_db=gain_db,
                                  leak_db=INF, only=True))
    return items


def reference_scores(root: Path) -> dict:
    """(case_id, delay, only) -> frozen score of the 10 dB, no-leakage oracle.

    ``only`` rows come from the lambda = inf ("only reinforcement") oracle of 003/004.
    """
    table = {}
    for delay, (relative, condition) in REFERENCE_SCORES.items():
        rows = json.loads((root / relative).read_text(encoding="utf-8"))["rows"]
        for row in rows:
            if row["condition"] != condition or float(row["factor"]) != 1.0:
                continue
            scale = float(row["scale"])
            if scale == 1.0:
                table[(row["case_id"], delay, False)] = float(row["Q"])
            elif math.isinf(scale) and condition == "ORACLE_D":
                table[(row["case_id"], delay, True)] = float(row["Q"])
    return table


def reuse_checks(results: list[dict], references: dict) -> list[dict]:
    checks = []
    for row in results:
        if row["leak_db"] != INF or row["gain_db"] != FROZEN_GAIN_DB:
            continue
        expected = references.get((row["case_id"], row["delay"], row["only"]))
        if expected is None:
            continue
        difference = abs(row["Q"] - expected)
        checks.append(dict(case_id=row["case_id"], delay=row["delay"], only=row["only"],
                           expected=expected,
                           recomputed=row["Q"], abs_difference=difference, ok=difference <= TOLERANCE))
    return checks


# ------------------------------------------------------------------- loading
_PARENT: Path | None = None
_RUN: Path | None = None
_CACHE: dict[str, dict] = {}


def _init_worker(parent: str, run: str) -> None:
    global _PARENT, _RUN
    _PARENT, _RUN = Path(parent), Path(run)
    sys.path.insert(0, str(_PARENT / "src"))


def load_case(run: Path, case: dict, gains_db: tuple[float, ...]) -> dict:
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
    gains = {g: case_gains(case, g) for g in gains_db}
    if FROZEN_GAIN_DB in gains and list(gains[FROZEN_GAIN_DB]) != list(case["gains"]):
        raise ValueError(f"Gaussian law at 10 dB does not reproduce the frozen gains: {case_id}")
    return dict(a=a, b=b, direct=direct, gains=gains)


def _all_gains(block: str) -> tuple[float, ...]:
    spec = BLOCKS[block]
    return tuple(sorted(set(spec["gains_db"]) | set(spec["only_gains_db"]) | {FROZEN_GAIN_DB}))


def _score_item(item: dict, case: dict) -> dict:
    from aar_pilot.run import score

    key = item["case_id"]
    if key not in _CACHE:
        _CACHE.clear()
        _CACHE[key] = load_case(_RUN, case, _all_gains(item["block"]))
    data = _CACHE[key]
    signal = waveform(data, item)
    started = perf_counter()
    value = score(data["a"], signal)
    return item | dict(Q=float(value), seconds=perf_counter() - started, **levels(signal),
                       pid=os.getpid(), gain_A=data["gains"][item["gain_db"]][0],
                       gain_B=data["gains"][item["gain_db"]][1])


# ---------------------------------------------------------------------- main
def main(args: argparse.Namespace) -> None:
    from aar_pilot.run import PARENT_SHA, checksum, read, revision, verify_parent

    mbstoi_select.select(getattr(args, "mbstoi", "reference"))

    verify_parent(args.parent)
    run = args.run.resolve()
    manifest_hash = checksum(run / "manifest.json")
    if manifest_hash != args.manifest_sha256:
        raise ValueError(f"unexpected frozen manifest: {manifest_hash}")
    manifest = read(run / "manifest.json")
    if manifest["split"] not in ("validation", "extra") or len(manifest["cases"]) != 18:
        raise ValueError("expected a frozen 18-case validation or extra (diagnostic-011) grid")
    cases = {case["case_id"]: case for case in manifest["cases"]}
    records = {cid: read(run / "records" / f"{cid}.json") for cid in cases}
    items = plan(sorted(cases), args.block)
    if args.limit:
        items = items[:args.limit]

    sys.path.insert(0, str(args.parent / "src"))
    _init_worker(str(args.parent), str(run))
    probe = _score_item(items[0], cases[items[0]["case_id"]])
    projected = len(items) * probe["seconds"] * 1.15 / args.workers + 60.0
    print(f"block={args.block} items={len(items)} probe_s={probe['seconds']:.3f} "
          f"workers={args.workers} projected_s={projected:.0f} max_s={args.max_seconds}", flush=True)
    if projected > args.max_seconds:
        raise SystemExit(f"projected {projected:.0f}s exceeds --max-seconds {args.max_seconds}")

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    from importlib import import_module
    mbstoi_impl = import_module("clarity.evaluator.mbstoi.mbstoi")
    started_utc = datetime.now(timezone.utc)
    write_json(output / "manifest.json", dict(
        kind=f"oracle_tolerance_{args.block}", created_utc=started_utc.isoformat(),
        run=str(run), run_manifest_sha256=manifest_hash, run_revision=manifest["revision"],
        parent_sha=PARENT_SHA, code_revision=revision(ROOT), pyclarity_version=version("pyclarity"),
        mbstoi_sha256=checksum(Path(mbstoi_impl.__file__)), **mbstoi_select.info(),
        grid={k: [("inf" if v == INF else v) for v in vals] for k, vals in BLOCKS[args.block].items()},
        gain_law="parent gaussian_attention_gain(azimuth, yaw, sigma_deg, maximum_gain_db)",
        leakage="s_hat_A = D(x_A + kappa x_B), s_hat_B = D(x_B + kappa x_A), kappa = 10^(-L/20)",
        n_items=len(items), limit=args.limit, workers=args.workers, probe_seconds=probe["seconds"],
        projected_seconds=projected, max_seconds=args.max_seconds,
        scope="validation only; oracle only; no separator rerun; reference lag 0"))

    wall = perf_counter()
    results = [probe]
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init_worker,
                             initargs=(str(args.parent), str(run))) as pool:
        ordered = sorted(items[1:], key=lambda it: it["case_id"])
        futures = [pool.submit(_score_item, item, cases[item["case_id"]]) for item in ordered]
        for done, future in enumerate(futures, 1):
            results.append(future.result())
            if done % 100 == 0:
                print(f"{done + 1}/{len(items)} scored; elapsed_s={perf_counter() - wall:.0f}",
                      flush=True)

    for row in results:
        case = cases[row["case_id"]]
        row.update(dyad_index=case["dyad_index"], separation_deg=case["separation_deg"],
                   side=case["side"], UNPROC=float(records[row["case_id"]]["scores"]["UNPROC"]),
                   delay_ms=1000.0 * row["delay"] / 44100.0)
        row["B"] = row["Q"] - row["UNPROC"]
    results.sort(key=lambda r: (r["case_id"], r["only"], r["delay"], r["gain_db"], -r["leak_db"]))
    checks = reuse_checks(results, reference_scores(args.references_root))
    write_json(output / "scores.json", dict(rows=[_jsonable(r) for r in results]))
    write_json(output / "reuse_checks.json", dict(tolerance=TOLERANCE, checks=checks,
                                                  all_ok=all(c["ok"] for c in checks)))
    seconds = [r["seconds"] for r in results]
    write_json(output / "timing.json", dict(
        started_utc=started_utc.isoformat(), ended_utc=datetime.now(timezone.utc).isoformat(),
        wall_seconds=perf_counter() - wall, mbstoi_calls=len(seconds),
        mbstoi_seconds_mean=float(np.mean(seconds)),
        mbstoi_seconds_p95=float(np.percentile(seconds, 95)), workers=args.workers))
    bad = [c for c in checks if not c["ok"]]
    print(f"surface complete: block={args.block}, {len(results)} calls, {len(checks)} reuse checks, "
          f"{len(bad)} mismatches", flush=True)
    if bad:
        raise SystemExit(f"control C1 failed: {bad[:3]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--block", choices=sorted(BLOCKS), required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--references-root", type=Path, default=ROOT)
    parser.add_argument("--limit", type=int, default=0, help="score only the first N items (dry run)")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--max-seconds", type=int, required=True)
    mbstoi_select.add_argument(parser)
    main(parser.parse_args())
