"""Gain law in G, no lambda (diagnostic-012, read-only re-score of frozen streams).

Every diagnostic up to 011 scaled the whole reinforcement by lambda:
    y = x + lambda * sum_j (g_j - 1) s_hat_j,  g_j from the 10 dB attention law.
This job applies the attention law directly at maximum gain G:
    g_j = 10^(G a_j / 20),  a_j = exp(-alpha_j^2 / (2 sigma^2)),  head on the target (alpha_A = 0),
    y   = x + sum_j (g_j - 1) s_hat_j[n - D]
with the alpha_B, separation, side and sigma (analytical optimum, ~0.4 x separation) of each frozen
scene. G in {6, 10, 14.5, 20} dB, plus "reinforcement only" (direct path dropped) at G = 20 dB.
The gains come from the pinned parent's ``gaussian_attention_gain``, the function that built them.

Two blocks, one job:
  separators  the frozen diagnostic-011 runs (27 dyads, 162 scenes) at D = 96/192/768:
              UNPROC, ORACLE0 (once per scene, D = 96 run), ORACLE_D, ORACLE_D_GATED (AUXIVA
              timeline gate), MASK, AUXIVA.
  nets        the diagnostic-008/010 TasNet inferences on the 18-scene re-renders with the target
              offset delta = 0, 4, 10 deg: NET (s_hat_B = 0, as in the original), ORACLE_D_A, ORACLE0_A.

Controls (the job aborts, after writing everything, if one fails):
  (i)  G = 10 dB is the lambda = 1 composition: every G = 10 score must equal the frozen
       lambda = 1 score with |dQ| <= 1e-12 (and the G = 10 gains must equal the frozen gains bit for bit).
  (ii) UNPROC re-scored must equal the frozen UNPROC with |dQ| <= 1e-12.
No separator or network is run; no test split; reference = clean target at lag 0, full [0, N).
Pre-registration: runs/diagnostic-012/PREREGISTRATION.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

for _variable in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[_variable] = "1"

import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aar_pilot import mbstoi_select  # noqa: E402
from aar_pilot.diagnostics import gate_from_blocks, shift  # noqa: E402

GAINS_DB = (6.0, 10.0, 14.5, 20.0)
ONLY_G_DB = 20.0
CONTROL_G_DB = 10.0
TOLERANCE = 1e-12
NET_DELIVERY = 96
ORACLE0_DELAY = 96
SEPARATOR_CONDITIONS = ("ORACLE0", "ORACLE_D", "ORACLE_D_GATED", "MASK", "AUXIVA")
SEPARATOR_ONLY = ("ORACLE_D", "MASK", "AUXIVA")
METHODS = ("MASK", "AUXIVA")
NETS = ("raw008", "small-raw", "small-ref", "small-raw-jit4", "small-ref-jit4", "small-refmulti-jit4")
OFFSETS = ("00", "04", "10")
FIELDS = ("block", "batch", "delay_samples", "offset_deg", "net", "case_id", "dyad", "separation_deg",
          "side", "condition", "G_dB", "only_reinforcement", "g_A", "g_B", "Q", "UNPROC", "B", "seconds")


# ---------------------------------------------------------------- gain law
def law_gains(case: dict, g_db: float) -> tuple[float, float]:
    """(g_A, g_B) of the parent attention law at maximum gain g_db, head on the target."""
    from aar_benchmark.attention import gaussian_attention_gain
    from aar_pilot.run import SIGMA

    sigma = float(case.get("sigma_deg", SIGMA[int(case["separation_deg"])]))
    sources = case.get("head_relative_sources")
    azimuths = ([float(s["azimuth_deg"]) for s in sources] if sources
                else [0.0, float(case["side"] * case["separation_deg"])])
    if azimuths[0] != 0.0 or abs(azimuths[1]) != float(case["separation_deg"]):
        raise ValueError(f"unexpected geometry in {case['case_id']}: {azimuths}")
    return tuple(gaussian_attention_gain(az, 0.0, sigma, g_db)[2] for az in azimuths)


def check_law(case: dict) -> None:
    """The G = 10 dB law must rebuild the frozen gains exactly (precondition of control i)."""
    if tuple(law_gains(case, CONTROL_G_DB)) != tuple(float(g) for g in case["gains"]):
        raise SystemExit(f"control (i) precondition: law(10 dB) != frozen gains for {case['case_id']}")


def compose(direct: np.ndarray, streams: list[np.ndarray | None], gains, only: bool,
            gate: np.ndarray | None = None) -> np.ndarray:
    """direct + sum_j (g_j - 1) stream_j, summed left to right like ``evaluation.reinforce``
    (and like diagnose_lambda_real.compose at scale 1), so G = 10 dB is bit-identical to lambda = 1.
    A None stream is absent (s_hat_B = 0 for the networks)."""
    terms = []
    for g, stream in zip(gains, streams):
        if stream is None:
            continue
        coefficient = g - 1.0
        terms.append(coefficient * stream if gate is None else coefficient * gate[:, None] * stream)
    if only:
        output = terms[0]
        for term in terms[1:]:
            output = output + term
        return output
    output = direct
    for term in terms:
        output = output + term
    return output


# ------------------------------------------------------------------ units
def separator_conditions(delay: int) -> tuple[str, ...]:
    """ORACLE0 does not depend on D: scored once per scene, in the D = 96 run (no duplicates)."""
    return SEPARATOR_CONDITIONS if delay == ORACLE0_DELAY else SEPARATOR_CONDITIONS[1:]


def separator_unit(unit: dict) -> list[dict]:
    """All scores of one (frozen run, scene)."""
    from aar_pilot.diagnose_lambda_real import load_case
    from aar_pilot.run import score

    run, case = Path(unit["run"]), unit["case"]
    data = load_case(run, case)
    if data["delay"] != unit["delay"]:
        raise ValueError(f"record delay {data['delay']} != {unit['delay']} in {case['case_id']}")
    clean = np.stack((data["a"], data["b"]), axis=1)
    delayed = shift(clean, data["delay"])
    streams = dict(ORACLE0=clean, ORACLE_D=delayed, ORACLE_D_GATED=delayed, **data["estimates"])
    out = []

    def add(condition, g_db, only, gains, waveform):
        started = perf_counter()
        q = float(score(data["a"], waveform))
        out.append(dict(condition=condition, G_dB=g_db, only_reinforcement=only, g_A=gains[0],
                        g_B=gains[1], Q=q, seconds=perf_counter() - started))

    add("UNPROC", 0.0, False, (1.0, 1.0), data["direct"])
    for g_db in GAINS_DB:
        gains = law_gains(case, g_db)
        for condition in separator_conditions(unit["delay"]):
            s = streams[condition]
            gate = data["gate"] if condition == "ORACLE_D_GATED" else None
            add(condition, g_db, False, gains, compose(data["direct"], [s[:, 0], s[:, 1]], gains, False, gate))
    gains = law_gains(case, ONLY_G_DB)
    for condition in SEPARATOR_ONLY:
        s = streams[condition]
        add(condition, ONLY_G_DB, True, gains, compose(data["direct"], [s[:, 0], s[:, 1]], gains, True))
    meta = dict(block="separators", batch=unit["batch"], delay_samples=unit["delay"], offset_deg="",
                net="", case_id=case["case_id"], dyad=case["case_id"].split("_")[0],
                separation_deg=case["separation_deg"], side=case["side"])
    return [meta | r for r in out]


def net_unit(unit: dict) -> list[dict]:
    """All scores of one (re-render, scene): shared oracles once, then every network's NET."""
    from aar_pilot.evaluate_tasnet import checked_wav, frozen_case
    from aar_pilot.evaluation import delayed
    from aar_pilot.run import score

    case = unit["case"]
    a, _, direct, _ = frozen_case(Path(unit["run"]), case["case_id"])
    streams = dict(ORACLE_D_A=delayed(a, NET_DELIVERY), ORACLE0_A=a)
    out = []

    def add(net, condition, g_db, only, gains, waveform):
        started = perf_counter()
        q = float(score(a, waveform))
        out.append(dict(net=net, condition=condition, G_dB=g_db, only_reinforcement=only,
                        g_A=gains[0], g_B=gains[1], Q=q, seconds=perf_counter() - started))

    add("", "UNPROC", 0.0, False, (1.0, 1.0), direct)
    for g_db in GAINS_DB:
        gains = law_gains(case, g_db)
        for condition, s in streams.items():
            add("", condition, g_db, False, gains, compose(direct, [s, None], gains, False))
    gains = law_gains(case, ONLY_G_DB)
    add("", "ORACLE_D_A", ONLY_G_DB, True, gains, compose(direct, [streams["ORACLE_D_A"], None], gains, True))
    for net, (inference, digest) in unit["estimates"].items():
        est = checked_wav(Path(inference) / "scenes" / case["case_id"] / "estimate_A.wav", digest)
        for g_db in GAINS_DB:
            gains = law_gains(case, g_db)
            add(net, "NET", g_db, False, gains, compose(direct, [est, None], gains, False))
        gains = law_gains(case, ONLY_G_DB)
        add(net, "NET", ONLY_G_DB, True, gains, compose(direct, [est, None], gains, True))
    meta = dict(block="nets", batch="", delay_samples=NET_DELIVERY, offset_deg=unit["offset"],
                case_id=case["case_id"], dyad=case["case_id"].split("_")[0],
                separation_deg=case["separation_deg"], side=case["side"])
    return [meta | r for r in out]


def _init_worker(parent: str) -> None:
    sys.path.insert(0, str(Path(parent) / "src"))


def run_unit(unit: dict) -> list[dict]:
    return (separator_unit if unit["block"] == "separators" else net_unit)(unit)


# ------------------------------------------------------------------- plan
def read(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    from aar_pilot.run import checksum
    return checksum(path)


def separator_units(plan: dict, limit: int | None) -> tuple[list[dict], dict]:
    """Units and the frozen expectations (lambda = 1 scores, recorded UNPROC)."""
    units, expected = [], {}
    for entry in plan["separators"]:
        run = Path(entry["run"])
        if sha256(run / "manifest.json") != entry["manifest_sha256"]:
            raise ValueError(f"frozen manifest changed: {run}")
        manifest = read(run / "manifest.json")
        if manifest["split"] not in ("validation", "extra") or len(manifest["cases"]) != 18:
            raise ValueError(f"expected an 18-case validation/extra grid: {run}")
        lam = [r for r in read(ROOT / entry["lambda_scores"])["rows"]
               if r.get("factor", 1.0) == 1.0 and r["scale"] == 1.0]
        for case in manifest["cases"][:limit]:
            check_law(case)
            cid, key = case["case_id"], (entry["batch"], entry["delay"])
            record = read(run / "records" / f"{cid}.json")
            expected[("separators", *key, cid, "UNPROC")] = (float(record["scores"]["UNPROC"]), "record UNPROC")
            for r in lam:
                if r["case_id"] == cid:
                    expected[("separators", *key, cid, r["condition"])] = (float(r["Q"]), entry["lambda_scores"])
            if ("separators", *key, cid, "ORACLE0") not in expected and "ORACLE0" in record["scores"]:
                expected[("separators", *key, cid, "ORACLE0")] = (float(record["scores"]["ORACLE0"]), "record ORACLE0")
            units.append(dict(block="separators", batch=entry["batch"], delay=entry["delay"],
                              run=str(run), case=case))
    return units, expected


def net_units(plan: dict, limit: int | None) -> tuple[list[dict], dict]:
    root, units, expected = Path(plan["nets"]["root"]), [], {}
    for offset in OFFSETS:
        render = root / f"render-d{offset}"
        cases = {c["case_id"]: c for c in read(render / "manifest.json")["cases"]}
        estimates = {}
        for net in NETS:
            inference = root / f"{net}-d{offset}-inference"
            meta = read(inference / "manifest.json")
            if Path(meta["run"]).resolve() != render.resolve():
                raise ValueError(f"{inference} was not run on {render}")
            if sha256(render / "manifest.json") != meta["run_manifest_sha256"]:
                raise ValueError(f"render changed since inference: {render}")
            frozen = read(ROOT / plan["nets"]["scores"].format(net=net, offset=offset))
            if frozen["inference_manifest_sha256"] != sha256(inference / "manifest.json"):
                raise ValueError(f"frozen scores are not of {inference}")
            for cid, q in frozen["unproc"].items():
                expected[("nets", offset, cid, "", "UNPROC")] = (float(q), f"{net} unproc")
            for r in frozen["rows"]:
                if r["lambda"] == 1.0:
                    owner = net if r["condition"] == "NET" else ""
                    expected.setdefault(("nets", offset, r["case_id"], owner, r["condition"]),
                                        (float(r["Q"]), f"{net}-d{offset} lambda=1"))
            for r in meta["rows"]:
                estimates.setdefault(r["case_id"], {})[net] = (str(inference), r["estimate_sha256"])
        for cid in sorted(cases)[:limit]:
            check_law(cases[cid])
            if set(estimates.get(cid, {})) != set(NETS):
                raise ValueError(f"missing network estimates for {cid} at d{offset}")
            units.append(dict(block="nets", offset=offset, run=str(render), case=cases[cid],
                              estimates=estimates[cid]))
    return units, expected


def controls(rows: list[dict], expected: dict) -> list[dict]:
    checks = []
    for r in rows:
        if r["condition"] == "UNPROC" or (r["G_dB"] == CONTROL_G_DB and not r["only_reinforcement"]):
            key = (("separators", r["batch"], r["delay_samples"], r["case_id"], r["condition"])
                   if r["block"] == "separators"
                   else ("nets", r["offset_deg"], r["case_id"], r["net"], r["condition"]))
            if key not in expected:
                continue
            value, source = expected[key]
            diff = abs(r["Q"] - value)
            checks.append(dict(control="ii" if r["condition"] == "UNPROC" else "i", key=list(map(str, key)),
                               source=source, expected=value, recomputed=r["Q"], abs_difference=diff,
                               ok=diff <= TOLERANCE))
    return checks


def with_benefit(rows: list[dict]) -> None:
    base = {}
    for r in rows:
        if r["condition"] == "UNPROC":
            base[(r["block"], r["batch"], r["delay_samples"], r["offset_deg"], r["case_id"])] = r["Q"]
    for r in rows:
        r["UNPROC"] = base[(r["block"], r["batch"], r["delay_samples"], r["offset_deg"], r["case_id"])]
        r["B"] = r["Q"] - r["UNPROC"]


# ------------------------------------------------------------------- main
def main(args: argparse.Namespace) -> None:
    from aar_pilot.run import PARENT_SHA, revision, verify_parent

    mbstoi_select.select(args.mbstoi)
    verify_parent(args.parent)
    _init_worker(str(args.parent))
    plan = read(args.plan)
    units, expected = [], {}
    if "separators" in args.blocks:
        u, e = separator_units(plan, args.limit_cases)
        units += u; expected |= e
    if "nets" in args.blocks:
        u, e = net_units(plan, args.limit_cases)
        units += u; expected |= e
    n_calls = sum(1 + 4 * len(separator_conditions(u["delay"])) + 3 if u["block"] == "separators" else 1 + 4 * 2 + 1 + 5 * len(NETS)
                  for u in units)

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    started_utc = datetime.now(timezone.utc)
    probe_t = perf_counter()
    first = run_unit(units[0])
    per_call = (perf_counter() - probe_t) / len(first)
    projected = n_calls * per_call * 1.15 / args.workers + 60.0
    print(f"units={len(units)} calls={n_calls} probe_s_per_call={per_call:.2f} workers={args.workers} "
          f"projected_s={projected:.0f} max_s={args.max_seconds}", flush=True)
    if projected > args.max_seconds:
        raise SystemExit(f"projected {projected:.0f}s exceeds --max-seconds {args.max_seconds}")
    manifest = dict(kind="causal_aar_gain_law_real", created_utc=started_utc.isoformat(),
                    code_revision=revision(ROOT), parent_sha=PARENT_SHA, plan=read(args.plan),
                    plan_sha256=sha256(args.plan), gains_db=list(GAINS_DB), only_reinforcement_g_db=ONLY_G_DB,
                    control_g_db=CONTROL_G_DB, tolerance=TOLERANCE, blocks=list(args.blocks),
                    limit_cases=args.limit_cases, n_units=len(units), n_calls=n_calls, workers=args.workers,
                    probe_seconds_per_call=per_call, projected_seconds=projected, **mbstoi_select.info(),
                    gain_law="parent gaussian_attention_gain(azimuth, 0, sigma_deg, G); head on the target")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")

    wall = perf_counter()
    rows = list(first)
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init_worker,
                             initargs=(str(args.parent),)) as pool:
        futures = [pool.submit(run_unit, u) for u in units[1:]]
        for done, future in enumerate(as_completed(futures), 2):
            rows += future.result()
            if done % 25 == 0:
                print(f"{done}/{len(units)} units; elapsed_s={perf_counter() - wall:.0f}", flush=True)
    with_benefit(rows)
    rows.sort(key=lambda r: (r["block"], str(r["batch"]), r["delay_samples"], r["offset_deg"], r["case_id"],
                             r["net"], r["condition"], r["G_dB"], r["only_reinforcement"]))
    with (output / "scores.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: (repr(r[k]) if isinstance(r[k], float) else r[k]) for k in FIELDS})
    checks = controls(rows, expected)
    n_i = sum(c["control"] == "i" for c in checks)
    n_ii = sum(c["control"] == "ii" for c in checks)
    bad = [c for c in checks if not c["ok"]]
    (output / "controls.json").write_text(json.dumps(dict(
        tolerance=TOLERANCE, n_control_i=n_i, n_control_ii=n_ii, max_abs_difference=max(
            (c["abs_difference"] for c in checks), default=None), all_ok=not bad and n_i > 0 and n_ii > 0,
        checks=checks), indent=1), encoding="utf-8")
    (output / "timing.json").write_text(json.dumps(dict(
        started_utc=started_utc.isoformat(), ended_utc=datetime.now(timezone.utc).isoformat(),
        wall_seconds=perf_counter() - wall, mbstoi_calls=len(rows),
        mbstoi_seconds_mean=float(np.mean([r["seconds"] for r in rows])), workers=args.workers), indent=1),
        encoding="utf-8")
    print(f"gain law x real complete: {len(rows)} calls; control (i) {n_i} checks, control (ii) {n_ii} "
          f"checks, {len(bad)} failures", flush=True)
    if len(rows) != n_calls:
        raise SystemExit(f"expected {n_calls} scores, got {len(rows)}")
    if bad or n_i == 0 or n_ii == 0:
        raise SystemExit(f"control failed (or empty): {bad[:3]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan", type=Path, required=True, help="runs/diagnostic-012/plan.json")
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--blocks", nargs="+", choices=("separators", "nets"), default=("separators", "nets"))
    parser.add_argument("--limit-cases", type=int, default=None, help="smoke: first N cases of each run")
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--max-seconds", type=int, required=True)
    mbstoi_select.add_argument(parser)
    main(parser.parse_args())
