"""Prepare or evaluate the locked diagnostic-013 final test.

This wrapper exists so GpuQueue can run each resumable batch as one Python job.
It does not choose models or inspect scores; the committed unlock is the sole
source of the model list.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


OFFSETS = (0, 4, 10)


def checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(python: Path, script: Path, *args: object) -> None:
    command = [str(python), str(script), *(str(value) for value in args)]
    print("+ " + subprocess.list2cmdline(command), flush=True)
    subprocess.run(command, check=True)


def common_run_args(args: argparse.Namespace) -> tuple[object, ...]:
    return (
        "--parent", args.parent,
        "--ears", args.ears,
        "--sofa", args.sofa,
        "--source-manifest", args.source_manifest,
        "--geometry", args.geometry,
        "--output", args.output / "frozen",
        "--n-fft", 64,
        "--deadline-policy", "drop",
        "--final-test", args.unlock,
    )


def prepare(args: argparse.Namespace) -> None:
    frozen = args.output / "frozen"
    manifest = frozen / "manifest.json"
    run_py = args.repo / "aar_pilot" / "run.py"
    render_py = args.repo / "aar_pilot" / "render_mismatch.py"
    if not manifest.is_file():
        run(args.mbstoi_python, run_py, "--stage", "freeze", "--timeout", 600,
            *common_run_args(args), "--mbstoi", "numba")
    digest = checksum(manifest)
    records = frozen / "records"
    if len(list(records.glob("*.json"))) != 18:
        run(args.mbstoi_python, run_py, "--stage", "grid", "--dyads", 3,
            "--manifest-sha256", digest, "--timeout", 1800,
            *common_run_args(args), "--mbstoi", "numba")
    if len(list(records.glob("*.json"))) != 18:
        raise RuntimeError("final grid did not produce exactly 18 records")
    for offset in OFFSETS:
        rendered = args.output / f"render-d{offset:02d}"
        if (rendered / "manifest.json").is_file():
            continue
        run(args.mbstoi_python, render_py,
            "--run", frozen, "--manifest-sha256", digest,
            "--ears", args.ears, "--sofa", args.sofa,
            "--offset", offset, "--output", rendered,
            "--final-test", args.unlock)
    print(json.dumps({"frozen_manifest_sha256": digest,
                      "records": len(list(records.glob('*.json'))),
                      "renders": [f"d{o:02d}" for o in OFFSETS]}, indent=2), flush=True)


def evaluate(args: argparse.Namespace) -> None:
    unlock = json.loads(args.unlock.read_text(encoding="utf-8"))
    unknown = set(args.nets) - set(unlock["nets"])
    if unknown:
        raise ValueError(f"networks absent from committed unlock: {sorted(unknown)}")
    evaluate_py = args.repo / "aar_pilot" / "evaluate_tasnet.py"
    for net in args.nets:
        checkpoint = args.checkpoints / net / "best.pt"
        if not checkpoint.is_file():
            raise FileNotFoundError(checkpoint)
        for offset in OFFSETS:
            rendered = args.output / f"render-d{offset:02d}"
            if not (rendered / "manifest.json").is_file():
                raise FileNotFoundError(f"missing prepared render: {rendered}")
            root = args.output / "results" / net
            inference = root / f"infer-d{offset:02d}"
            scores = root / f"score-d{offset:02d}"
            if not (inference / "manifest.json").is_file():
                run(args.torch_python, evaluate_py, "infer",
                    "--checkpoint", checkpoint, "--run", rendered,
                    "--output", inference, "--final-test", args.unlock)
            if not (scores / "scores.json").is_file():
                run(args.mbstoi_python, evaluate_py, "score",
                    "--inference", inference, "--parent", args.parent,
                    "--output", scores, "--workers", args.workers,
                    "--final-test", args.unlock, "--gains-db", 20, 10,
                    "--mbstoi", "numba")
    print(json.dumps({"completed_networks": args.nets,
                      "offsets_deg": OFFSETS, "gains_db": [20, 10]}, indent=2), flush=True)


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--unlock", type=Path, required=True)
    ap.add_argument("--parent", type=Path, required=True)
    ap.add_argument("--ears", type=Path, required=True)
    ap.add_argument("--sofa", type=Path, required=True)
    ap.add_argument("--source-manifest", type=Path, required=True)
    ap.add_argument("--geometry", type=Path, required=True)
    ap.add_argument("--mbstoi-python", type=Path, required=True)
    sub = ap.add_subparsers(dest="stage", required=True)
    sub.add_parser("prepare")
    ev = sub.add_parser("evaluate")
    ev.add_argument("--torch-python", type=Path, required=True)
    ev.add_argument("--checkpoints", type=Path, required=True)
    ev.add_argument("--workers", type=int, default=12)
    ev.add_argument("--nets", nargs="+", required=True)
    return ap


def main() -> None:
    args = parser().parse_args()
    (prepare if args.stage == "prepare" else evaluate)(args)


if __name__ == "__main__":
    main()
