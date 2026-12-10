"""Evaluate a trained MIMO TasNet (diagnostics 008/010) on an 18-scene validation grid.

The grid is either the frozen ``validation-lowlat-64`` run or a diagnostic-010 mismatch
re-render of the same 18 scenes (``render_mismatch.py``: target moved off the look direction).

Two stages, because PyTorch and pyclarity live in different environments on the RTX:

``infer`` (torch): runs the network on each frozen 44.1 kHz mixture from sample 0, writes
the delivered target estimate (decoder output delayed by DELIVERY = 96 samples, no
resampling), measures the effective lag against the clean target by cross-correlation,
re-checks causality of the trained weights by perturbation, measures the equivalent
leakage (``measure_leakage.measure``) and the GPU real-time factor.

``score`` (pyclarity): official MBSTOI, reference = clean target at lag 0, full [0, N).
    NET          y = x + lambda (g_A - 1) s_hat_A          (no B stream: s_hat_B = 0)
    ORACLE_D_A   y = x + lambda (g_A - 1) D_96(x_A)
    ORACLE0_A    y = x + lambda (g_A - 1) x_A
    UNPROC       y = x   (scored here once per scene; must equal the frozen record when present)
lambda in {1, 1.5, 2, 3}; B = Q - Q(UNPROC), L_delay = Q0 - QD, L_res = QD - Q.
The network extracts only the look-direction target, so the B reinforcement (g_B - 1 ~ 0.05)
is dropped for the network and for its matched oracles alike.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

for _variable in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(_variable, "1")

import numpy as np
import soundfile as sf

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aar_pilot import final_test, mbstoi_select  # noqa: E402
from aar_pilot.evaluation import delayed  # noqa: E402
from aar_pilot.measure_leakage import measure  # noqa: E402

DELIVERY = 96
LAMBDAS = (1.0, 1.5, 2.0, 3.0)
CONDITIONS = ("NET", "ORACLE_D_A", "ORACLE0_A")
MAX_LAG = 400


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=1), encoding="utf-8")


def checked_wav(path: Path, digest: str) -> np.ndarray:
    if sha256(path) != digest:
        raise ValueError(f"WAV changed: {path}")
    audio, rate = sf.read(path, always_2d=True, dtype="float64")
    if rate != 44100 or audio.shape[1] != 2 or not np.isfinite(audio).all():
        raise ValueError(f"unexpected WAV: {path}")
    return audio


def frozen_case(run: Path, case_id: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    record = read_json(run / "records" / f"{case_id}.json")
    if record["status"] != "valid":
        raise ValueError(f"invalid record {case_id}")
    scene = run / "scenes" / case_id
    a = checked_wav(scene / "source_A.wav", record["references_sha256"]["source_A"])
    b = checked_wav(scene / "source_B.wav", record["references_sha256"]["source_B"])
    direct = checked_wav(scene / "mixture.wav", record["input_sha256"])
    if not np.array_equal(a + b, direct):
        raise ValueError("sources do not reconstruct the mixture")
    return a, b, direct, record


def effective_lag(estimate: np.ndarray, target: np.ndarray, max_lag: int = MAX_LAG) -> int:
    """Lag (samples) maximizing the normalized correlation of the estimate with the target."""
    n = len(target)
    best, arg = -np.inf, 0
    for lag in range(max_lag + 1):
        e, t = estimate[lag:], target[:n - lag]
        value = np.sum(e * t) / (np.linalg.norm(e) * np.linalg.norm(t) + 1e-20)
        if value > best:
            best, arg = value, lag
    return arg


def load_model(checkpoint: Path, device):
    import torch
    from aar_pilot.tasnet import VARIANTS, build_model
    from aar_pilot.train_tasnet import SMOKE

    package = torch.load(checkpoint, map_location=device, weights_only=False)
    config = package["config"]
    from aar_pilot.tasnet import delivery_samples
    win, stride = int(config.get("win", 64)), int(config.get("stride", 32))
    if config["delivery_samples"] != delivery_samples(win, stride):
        raise ValueError("checkpoint delivery delay differs from its encoder window/hop")
    variant = config["variant"]
    size = config.get("size") or (SMOKE if config["smoke"] else VARIANTS[variant]["size"])
    reference = None
    if VARIANTS[variant]["reference"]:  # placeholder of the right shape; the HRIRs come from the checkpoint
        dirs = config.get("reference_directions_deg") or [0.0]
        shape = (2,) if variant != "small-refmulti" else (len(dirs), 2)
        reference = torch.zeros(*shape, int(config["reference_taps"]))
    model = build_model(variant, size, reference, win=win, stride=stride)
    model.load_state_dict(package["model"])  # strict: includes the saved reference HRIRs
    return model.to(device).eval(), package


def infer(args) -> None:
    import torch

    run = args.run.resolve()
    manifest = read_json(run / "manifest.json")
    run_digest = sha256(run / "manifest.json")
    if args.manifest_sha256 is None:
        # Only a diagnostic-010 re-render may be used without a pre-declared digest; its
        # digest is recorded here and re-checked by the score stage.
        if manifest.get("kind") != "diagnostic-010 mismatch":
            raise ValueError("--manifest-sha256 is required for the frozen validation run")
    elif run_digest != args.manifest_sha256:
        raise ValueError("unexpected frozen manifest")
    final_test.check_manifest(manifest, getattr(args, "final_test", None))
    if manifest["split"] not in ("validation", "test") or len(manifest["cases"]) != 18:
        raise ValueError("expected the frozen 18-case validation grid (or the gated final test)")
    if manifest["split"] == "test" and args.checkpoint.resolve().parent.name not in manifest["final_test"]["nets"]:
        raise ValueError("this network is not named in the final-test unlock")
    device = torch.device("cuda" if torch.cuda.is_available() and not args.cpu else "cpu")
    model, package = load_model(args.checkpoint, device)
    STRIDE, DELIVERY = model.stride, model.delivery  # 32/96 (64/32 encoder) or 8/24 (16/8)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    for index, case in enumerate(manifest["cases"]):
        cid = case["case_id"]
        a, b, direct, record = frozen_case(run, cid)
        n = len(direct)
        padded = np.pad(direct, ((0, (-n) % STRIDE), (0, 0)))
        x = torch.from_numpy(padded.T[None].astype(np.float32)).to(device)
        with torch.no_grad():
            if device.type == "cuda":
                torch.cuda.synchronize()
            started = perf_counter()
            y = model.deliver(x)
            if device.type == "cuda":
                torch.cuda.synchronize()
            seconds = perf_counter() - started
        estimate = y[0].double().cpu().numpy().T[:n]
        scene = out / "scenes" / cid
        scene.mkdir(parents=True)
        sf.write(scene / "estimate_A.wav", estimate, 44100, subtype="DOUBLE")
        streams = np.stack((estimate, np.zeros_like(estimate)), axis=1)
        leak = measure(streams, a, b, DELIVERY, DELIVERY)["A"]
        rows.append(dict(case_id=cid, dyad_index=case["dyad_index"], separation_deg=case["separation_deg"],
                         side=case["side"], estimate_sha256=sha256(scene / "estimate_A.wav"),
                         lag_samples=effective_lag(estimate, a), forward_seconds=seconds,
                         rtf_gpu=seconds / (n / 44100), **{f"A_{k}": v for k, v in leak.items() if k != "ears"}))
        print(f"{cid} lag={rows[-1]['lag_samples']} leak_eq={leak['leak_eq_dB']:.1f} dB "
              f"rtf={rows[-1]['rtf_gpu']:.4f}", flush=True)
        if index == 0:
            causal = causality_check(args.checkpoint, direct)
    write_json(out / "manifest.json", dict(
        kind="diagnostic-008 inference", created_utc=datetime.now(timezone.utc).isoformat(),
        checkpoint=str(args.checkpoint.resolve()), checkpoint_sha256=sha256(args.checkpoint),
        checkpoint_epoch=package.get("epoch"), checkpoint_val_loss=package.get("val_loss"),
        config=package["config"], run=str(run), run_manifest_sha256=run_digest,
        run_kind=manifest.get("kind", "frozen validation"), split=manifest["split"], target_offset_deg=manifest.get("target_offset_deg", 0.0),
        delivery_samples=DELIVERY, device=str(device), causality_check=causal, rows=rows))
    lags = sorted({r["lag_samples"] for r in rows})
    print(f"inference complete; measured lags {lags} (declared {DELIVERY}); causality {causal['ok']}",
          flush=True)


def causality_check(checkpoint: Path, direct: np.ndarray) -> dict:
    """Trained weights, CPU float64: a change at sample k cannot alter delivered[:k]."""
    import torch
    model, _ = load_model(checkpoint, torch.device("cpu"))
    model = model.double()
    x = torch.from_numpy(direct[:2 * 44096].T[None].copy())
    k = 44100 + 7
    y = x.clone()
    y[..., k:] = torch.flip(y[..., k:], dims=(-1,))
    with torch.no_grad():
        a, b = model.deliver(x), model.deliver(y)
    unchanged = bool(torch.equal(a[..., :k], b[..., :k]))
    first = torch.nonzero((a - b).abs().sum(dim=(0, 1)) > 0)
    onset = int(first[0]) - k if len(first) else None
    return dict(ok=unchanged, perturbation_sample=k, first_changed_offset=onset)


# ------------------------------------------------------------------- scoring
_PARENT = None
_DATA: dict = {}


def _init_worker(parent: str) -> None:
    global _PARENT
    _PARENT = parent
    sys.path.insert(0, str(Path(parent) / "src"))


def compose(direct, stream_a, gains, scale):
    return direct + scale * (gains[0] - 1.0) * stream_a


def _score(item: dict) -> dict:
    from aar_pilot.run import score

    key = (item["run"], item["inference"], item["case_id"])
    if key not in _DATA:
        _DATA.clear()
        a, _, direct, record = frozen_case(Path(item["run"]), item["case_id"])
        est = checked_wav(Path(item["inference"]) / "scenes" / item["case_id"] / "estimate_A.wav",
                          item["estimate_sha256"])
        _DATA[key] = dict(a=a, direct=direct, est=est, gains=tuple(item["gains"]))
    d = _DATA[key]
    started = perf_counter()
    if item["condition"] == "UNPROC":
        q = score(d["a"], d["direct"])
    else:
        stream = dict(NET=d["est"], ORACLE_D_A=delayed(d["a"], item.get("delivery", DELIVERY)), ORACLE0_A=d["a"])[item["condition"]]
        if "G_dB" in item:  # diagnostic-013: attention law at maximum gain G, head on the target
            g_a = 10.0 ** (item["G_dB"] / 20.0)   # alpha_A = 0 -> a_A = 1; s_hat_B = 0 as before
            q = score(d["a"], d["direct"] + (g_a - 1.0) * stream)
        else:
            q = score(d["a"], compose(d["direct"], stream, d["gains"], item["lambda"]))
    return {k: v for k, v in item.items() if k not in ("run", "inference")} | dict(
        Q=float(q), seconds=perf_counter() - started)


def with_benefit(scored: list[dict], run: Path, n_levels: int = len(LAMBDAS)) -> tuple[list[dict], dict, dict]:
    """B = Q - UNPROC per scene. Frozen run: keep its recorded UNPROC (as in diagnostic-008)
    and report the re-score difference as a check. Mismatch re-render: no record, the fresh
    UNPROC is the baseline."""
    fresh = {r["case_id"]: r["Q"] for r in scored if r["condition"] == "UNPROC"}
    unproc, check = {}, {}
    for cid, q in fresh.items():
        frozen = read_json(run / "records" / f"{cid}.json").get("scores", {}).get("UNPROC")
        unproc[cid] = q if frozen is None else float(frozen)
        if frozen is not None:
            check[cid] = q - float(frozen)
    rows = [r | dict(UNPROC=unproc[r["case_id"]], B=r["Q"] - unproc[r["case_id"]])
            for r in scored if r["condition"] != "UNPROC"]
    if len(rows) != len(fresh) * len(CONDITIONS) * n_levels:
        raise ValueError("missing UNPROC or condition rows")
    return rows, unproc, check


def score_stage(args) -> None:
    from aar_pilot.run import verify_parent

    mbstoi_select.select(getattr(args, "mbstoi", "reference"))

    verify_parent(args.parent)
    inference = args.inference.resolve()
    meta = read_json(inference / "manifest.json")
    run = Path(meta["run"])
    if sha256(run / "manifest.json") != meta["run_manifest_sha256"]:
        raise ValueError("frozen run changed since inference")
    run_manifest = read_json(run / "manifest.json")
    final_test.check_manifest(run_manifest, getattr(args, "final_test", None))
    cases = {c["case_id"]: c for c in run_manifest["cases"]}
    base = [dict(run=str(run), inference=str(inference), case_id=r["case_id"],
                 estimate_sha256=r["estimate_sha256"], gains=cases[r["case_id"]]["gains"],
                 delivery=int(meta.get("delivery_samples", DELIVERY))) for r in meta["rows"]]
    if args.gains_db:
        levels = [dict(G_dB=float(g)) for g in args.gains_db]
        unproc = dict(G_dB=0.0)
    else:
        levels = [{"lambda": lam} for lam in LAMBDAS]
        unproc = {"lambda": 0.0}
    items = ([b | dict(condition="UNPROC", **unproc) for b in base]
             + [b | dict(condition=c, **lv) for b in base for c in CONDITIONS for lv in levels])
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    _init_worker(str(args.parent))
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init_worker,
                             initargs=(str(args.parent),)) as pool:
        scored = list(pool.map(_score, items))
    rows, unproc, unproc_check = with_benefit(scored, run, len(levels))
    for row in rows:
        c = cases[row["case_id"]]
        row.update(dyad_index=c["dyad_index"], separation_deg=c["separation_deg"], side=c["side"])
    write_json(out / "scores.json", dict(
        definition=__doc__, inference_manifest_sha256=sha256(inference / "manifest.json"),
        run_kind=meta.get("run_kind"), target_offset_deg=meta.get("target_offset_deg", 0.0),
        unproc=unproc, unproc_rescore_minus_frozen=unproc_check, **mbstoi_select.info(),
        lambdas=None if args.gains_db else LAMBDAS, gains_db=args.gains_db, conditions=CONDITIONS, delivery_samples=int(meta.get("delivery_samples", DELIVERY)),
        wall_seconds=perf_counter() - started, rows=rows))
    key = "G_dB" if args.gains_db else "lambda"
    for lv in levels:
        b = {c: np.mean([r["B"] for r in rows if r["condition"] == c and r[key] == lv[key]])
             for c in CONDITIONS}
        print(f"{key}={lv[key]}: " + "  ".join(f"B_{c}={v:+.4f}" for c, v in b.items()), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="stage", required=True)
    p = sub.add_parser("infer")
    p.add_argument("--checkpoint", type=Path, required=True)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--manifest-sha256", default=None,
                   help="required for the frozen run; omitted only for a diagnostic-010 mismatch render")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--cpu", action="store_true")
    p.add_argument("--final-test", type=Path, help="final-test unlock the frozen test run was made with")
    s = sub.add_parser("score")
    s.add_argument("--inference", type=Path, required=True)
    s.add_argument("--parent", type=Path, required=True)
    s.add_argument("--output", type=Path, required=True)
    s.add_argument("--workers", type=int, default=12)
    s.add_argument("--final-test", type=Path, help="final-test unlock the frozen test run was made with")
    s.add_argument("--gains-db", type=float, nargs="+", default=None,
                   help="score with the attention law at these maximum gains G (dB) instead of lambda")
    mbstoi_select.add_argument(s)
    options = parser.parse_args()
    (infer if options.stage == "infer" else score_stage)(options)
