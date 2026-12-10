"""diagnostic-010: re-render the 18 frozen validation scenes with the target off the look direction.

Same EARS excerpts, scales, AAR gains and interferer HRIR as ``validation-lowlat-64``; only
the target's measured KEMAR direction moves by ``offset`` degrees towards the interferer
(azimuth = offset * side). Every network still assumes the target at 0 deg, so this probes
the look-direction assumption (and, for NET-SMALL-REF, target leakage into the blocking
reference u). ``--offset 0`` is the control: it must reproduce the frozen source images.

Output layout mirrors the frozen run (manifest.json, records/, scenes/<case>/{source_A,
source_B, mixture}.wav as float64), so ``evaluate_tasnet.py infer/score`` read it unchanged.
UNPROC is not stored: the score stage computes it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "provenance" / "rtx-20261203"))
sys.path.insert(0, str(ROOT))
from aar_pilot import final_test  # noqa: E402

FS = 44100
DISTANCE_M = 1.7
CONTROL_TOL = 1e-6  # frozen images were stored as float WAV


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def target_azimuth(case: dict, offset_deg: float) -> float:
    """The target moves towards the interferer: azimuth = offset * side (side = sign of B)."""
    az_a, az_b = (float(s["azimuth_deg"]) for s in case["head_relative_sources"])
    if az_a != 0.0 or np.sign(az_b) != case["side"]:
        raise ValueError(f"unexpected frozen geometry for {case['case_id']}")
    if not 0 <= offset_deg < case["separation_deg"]:
        raise ValueError("offset must stay between the look direction and the interferer")
    return offset_deg * case["side"]


def fit(x: np.ndarray, n: int) -> np.ndarray:
    return np.pad(x, ((0, max(n - len(x), 0)), (0, 0)))[:n]


def render(args) -> None:
    from jaes_kemar_60deg_sweep import horizontal_hrirs, matched_direction
    from jaes_oracle_pilot import binaural_image, excerpt

    run = args.run.resolve()
    if sha256(run / "manifest.json") != args.manifest_sha256:
        raise ValueError("unexpected frozen manifest")
    frozen = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    final_test.check_manifest(frozen, getattr(args, "final_test", None))
    if frozen["split"] not in ("validation", "test") or len(frozen["cases"]) != 18:
        raise ValueError("expected the frozen 18-case validation grid (or the gated final test)")
    if sha256(args.sofa) != frozen["sofa_sha256"]:
        raise ValueError("SOFA differs from the frozen run")
    hrirs, _ = horizontal_hrirs(args.sofa, DISTANCE_M)
    ears = args.ears.resolve(strict=True)
    out = args.output.resolve()
    (out / "records").mkdir(parents=True, exist_ok=False)
    cases, checks = [], {}
    for case in frozen["cases"]:
        cid, scene = case["case_id"], case["scene"]
        az_a = matched_direction(target_azimuth(case, args.offset), hrirs)
        az_b = matched_direction(float(case["head_relative_sources"][1]["azimuth_deg"]), hrirs)
        dry = {}
        for x in "AB":
            src = scene[f"source_{x}"]
            path = (ears / src["relative_path"]).resolve(strict=True)
            if sha256(path) != src["sha256"]:
                raise ValueError(f"EARS file changed: {path}")
            dry[x] = excerpt(path, frozen["seconds"]) * scene[f"source_{x}_scale_linear"]
        old_a, _ = sf.read(run / "scenes" / cid / "source_A.wav", always_2d=True, dtype="float64")
        old_b, _ = sf.read(run / "scenes" / cid / "source_B.wav", always_2d=True, dtype="float64")
        n = len(old_a)
        image_a = fit(binaural_image(dry["A"], list(hrirs[az_a])), n)
        image_b = fit(binaural_image(dry["B"], list(hrirs[az_b])), n)
        # The interferer is untouched: its image must equal the frozen one. The target too at offset 0.
        err_b = float(np.max(np.abs(image_b - old_b)))
        err_a = float(np.max(np.abs(image_a - old_a)))
        if err_b > CONTROL_TOL or (args.offset == 0 and err_a > CONTROL_TOL):
            raise ValueError(f"{cid}: re-render does not reproduce the frozen images "
                             f"(A {err_a:.2e}, B {err_b:.2e})")
        checks[cid] = dict(max_abs_err_B=err_b, max_abs_err_A=err_a)
        folder = out / "scenes" / cid
        folder.mkdir(parents=True)
        digests = {}
        for name, x in (("source_A", image_a), ("source_B", image_b), ("mixture", image_a + image_b)):
            sf.write(folder / f"{name}.wav", x, FS, subtype="DOUBLE")
            digests[name] = sha256(folder / f"{name}.wav")
        (out / "records" / f"{cid}.json").write_text(json.dumps(dict(
            status="valid", input_sha256=digests["mixture"], scores={},
            references_sha256={k: digests[k] for k in ("source_A", "source_B")}), indent=1), encoding="utf-8")
        cases.append({k: case[k] for k in ("case_id", "dyad_index", "separation_deg", "side", "gains")}
                     | dict(target_azimuth_deg=az_a, interferer_azimuth_deg=az_b))
        print(f"{cid}: target {az_a:+.0f} deg, interferer {az_b:+.0f} deg, "
              f"err A {err_a:.1e} B {err_b:.1e}", flush=True)
    (out / "manifest.json").write_text(json.dumps(dict(
        kind="diagnostic-010 mismatch", split=frozen["split"],
        **({"final_test": frozen["final_test"]} if frozen["split"] == "test" else {}),
        target_offset_deg=args.offset,
        created_utc=datetime.now(timezone.utc).isoformat(), frozen_run=str(run),
        frozen_manifest_sha256=args.manifest_sha256, sofa_sha256=frozen["sofa_sha256"],
        seconds=frozen["seconds"], reproduction_checks=checks, cases=cases), indent=1), encoding="utf-8")
    print(f"rendered 18 scenes, target offset {args.offset} deg towards B", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--manifest-sha256", required=True)
    p.add_argument("--ears", type=Path, required=True)
    p.add_argument("--sofa", type=Path, required=True)
    p.add_argument("--offset", type=float, required=True, help="degrees towards the interferer")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--final-test", type=Path, help="final-test unlock the frozen test run was made with")
    render(p.parse_args())
