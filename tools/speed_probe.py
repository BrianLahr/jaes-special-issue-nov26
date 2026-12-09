"""Training speed probe on the RTX (diagnostic-013 planning; short, no result is kept).

Phase 0  data loader: scenes/s of one SceneSampler process (WAV vs .npy cache if given).
Phase 1  each planned architecture alone: mean step time (batch 8) of the 2nd short epoch.
Phase 2  several trainings at once on the GPU: step time of each, GPU utilisation and memory
         (nvidia-smi every 2 s), to decide whether to train nets in parallel.
Phase 3  torch.compile on small-raw L16, if it works on this Windows box.

  python tools/speed_probe.py --out <scratch> --ears ... --sofa ... --scenes-manifest ...
         --validation-run-manifest ... [--ears-cache <npy dir>] [--workers 20]
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOLO = [("raw-L64", "raw", 64, 32), ("small-raw-L64", "small-raw", 64, 32),
        ("small-raw-L16", "small-raw", 16, 8), ("small-ref-L16", "small-ref", 16, 8)]
GROUPS = [["small-raw-L16", "small-ref-L16"], ["small-raw-L16", "small-ref-L16", "small-raw-L64"]]
SPEC = {n: (v, w, s) for n, v, w, s in SOLO}


def gpu_sampler(samples: list, stop: threading.Event):
    while not stop.is_set():
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used",
                                  "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10)
            u, m = (float(v) for v in out.stdout.strip().split(","))
            samples.append((time.time(), u, m))
        except Exception:
            pass
        stop.wait(2.0)


def launch(name, args, out, workers, extra=()):
    v, w, s = SPEC[name]
    data = ["--ears", args.ears, "--sofa", args.sofa, "--scenes-manifest", args.scenes_manifest,
            "--validation-run-manifest", args.validation_run_manifest]
    if args.ears_cache:
        data += ["--ears-cache", args.ears_cache]
    cmd = [sys.executable, str(ROOT / "aar_pilot" / "train_tasnet.py"), "--variant", v, *data,
           "--output", str(out), "--win", str(w), "--stride", str(s), "--workers", str(workers),
           "--steps-per-epoch", str(args.steps), "--val-examples", "16", "--max-epochs", "2",
           "--max-hours", "0", "--no-early-stop", *extra]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def step_of(out: Path):
    rows = list(csv.DictReader((out / "log.csv").open())) if (out / "log.csv").exists() else []
    return float(rows[-1]["step_s"]) if len(rows) >= 2 else None


def run_group(names, args, tag, workers, extra=()):
    samples, stop = [], threading.Event()
    th = threading.Thread(target=gpu_sampler, args=(samples, stop), daemon=True)
    th.start()
    t0 = time.time()
    procs = {n: (launch(n, args, args.out / tag / n, workers, extra), args.out / tag / n) for n in names}
    logs = {n: p.communicate()[0] for n, (p, _) in procs.items()}
    stop.set(); th.join()
    # GPU stats over the training part only (skip the first 25% = start-up/validation rendering)
    busy = [s for s in samples if s[0] > t0 + 0.25 * (time.time() - t0)]
    res = dict(group=tag, nets=names, workers_each=workers, extra=list(extra), wall_s=time.time() - t0,
               step_s={n: step_of(o) for n, (_, o) in procs.items()},
               gpu_util_mean=sum(s[1] for s in busy) / max(len(busy), 1),
               gpu_mem_max_mib=max((s[2] for s in samples), default=None),
               ok={n: p.returncode == 0 for n, (p, _) in procs.items()})
    print(json.dumps(res), flush=True)
    for n, (p, _) in procs.items():
        if p.returncode:
            print(f"--- {n} failed:\n{logs[n][-3000:]}", flush=True)
    return res


def loader_rate(args):
    sys.path.insert(0, str(ROOT))
    from aar_pilot.tasnet_data import SceneSampler, load_hrirs, speaker_split
    split = speaker_split(Path(args.scenes_manifest), Path(args.validation_run_manifest))
    hrirs = load_hrirs(Path(args.sofa))
    out = {}
    for label, cache in (("wav", None), ("npy", args.ears_cache)):
        if label == "npy" and not cache:
            continue
        s = SceneSampler(Path(args.ears), split["train"], hrirs, 99, cache=cache)
        s.scene(0)
        t0 = time.perf_counter()
        for i in range(1, 41):
            s.scene(i)
        out[label] = 40 / (time.perf_counter() - t0)
    print(json.dumps(dict(loader_scenes_per_s_one_process=out)), flush=True)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--steps", type=int, default=120)
    p.add_argument("--workers", type=int, default=20)
    p.add_argument("--ears-cache", default=None)
    for a in ("--ears", "--sofa", "--scenes-manifest", "--validation-run-manifest"):
        p.add_argument(a, required=True)
    p.add_argument("--skip-compile", action="store_true")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    results = dict(loader=loader_rate(args), solo=[], groups=[], compile=None)
    for name, *_ in SOLO:
        results["solo"].append(run_group([name], args, f"solo-{name}", args.workers))
    for g in GROUPS:
        results["groups"].append(run_group(g, args, "group-" + "+".join(g), max(4, args.workers // len(g))))
    if not args.skip_compile:
        results["compile"] = run_group(["small-raw-L16"], args, "compile-small-raw-L16", args.workers, ("--compile",))
    (args.out / "speed_probe.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
