"""diagnostic-013: train the final networks to a fixed 60-epoch budget, then infer and score each.

Every net in --nets runs its own chain, concurrently with the others in this job (one GPU):
  1. (resumed nets) copy the old training folder to <out>/<net> once, so 008/010 stay untouched;
  2. train_tasnet.py --max-epochs E --no-early-stop --max-hours 0 (checkpoint every epoch);
  3. evaluate_tasnet.py infer with best.pt (best validation within the E epochs) on each run;
  4. evaluate_tasnet.py score --gains-db ... --mbstoi numba on each inference.
A chain that fails stops only itself; the job exits non-zero if any chain failed.
Pre-registration: runs/diagnostic-013/PREREGISTRATION.md.

  python tools/run_final_nets.py --config runs/diagnostic-013/final_nets.json --nets small-raw-L16 small-ref-L16
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def log(path: Path, text: str):
    with path.open("a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {text}\n")
    print(f"{path.parent.name}: {text}", flush=True)


def run(cmd: list[str], chain_log: Path, out_log: Path) -> None:
    log(chain_log, "RUN " + " ".join(cmd))
    with out_log.open("a", encoding="utf-8") as f:
        r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT)
    if r.returncode:
        raise RuntimeError(f"exit {r.returncode}: {cmd[1:3]}")


def chain(net: dict, cfg: dict, failures: list):
    out = Path(cfg["output"]) / net["name"]
    try:
        if net.get("resume_from") and not out.exists():
            src = Path(net["resume_from"])
            out.mkdir(parents=True)
            for name in ("last.pt", "best.pt", "log.csv", "config.json", "train_summary.json"):
                if (src / name).exists():
                    shutil.copy2(src / name, out / name)
        out.mkdir(parents=True, exist_ok=True)
        chain_log = out / "chain.log"
        log(chain_log, f"start {net['name']}")
        train = [cfg["torch_python"], str(ROOT / "aar_pilot" / "train_tasnet.py"), "--variant", net["variant"],
                 *cfg["data_args"], "--output", str(out), "--win", str(net["win"]), "--stride", str(net["stride"]),
                 "--target-jitter-deg", str(net.get("jitter_deg", 0.0)), "--max-epochs", str(cfg["epochs"]),
                 "--no-early-stop", "--max-hours", "0", "--workers", str(cfg["loader_workers"])]
        done = out / "train_summary.json"
        if done.exists() and json.loads(done.read_text())["state"]["epoch"] == cfg["epochs"]:
            log(chain_log, "already trained (e.g. on the laptop): inference and scoring only")
        else:
            run(train, chain_log, out / "train.out")
        summary = json.loads((out / "train_summary.json").read_text())
        if summary["state"]["epoch"] != cfg["epochs"]:
            raise RuntimeError(f"trained {summary['state']['epoch']} epochs, expected {cfg['epochs']}")
        for ev in cfg["evaluation_runs"]:
            inf = out / f"infer-{ev['name']}"
            if not (inf / "manifest.json").exists():
                cmd = [cfg["torch_python"], str(ROOT / "aar_pilot" / "evaluate_tasnet.py"), "infer",
                       "--checkpoint", str(out / "best.pt"), "--run", ev["run"], "--output", str(inf)]
                if ev.get("manifest_sha256"):
                    cmd += ["--manifest-sha256", ev["manifest_sha256"]]
                run(cmd, chain_log, out / "eval.out")
            sco = out / f"score-{ev['name']}"
            if not (sco / "scores.json").exists():
                run([cfg["mbstoi_python"], str(ROOT / "aar_pilot" / "evaluate_tasnet.py"), "score",
                     "--inference", str(inf), "--parent", cfg["parent"], "--output", str(sco),
                     "--workers", str(cfg["score_workers"]), "--mbstoi", "numba",
                     "--gains-db", *map(str, cfg["gains_db"])], chain_log, out / "eval.out")
        log(chain_log, "done")
    except Exception as error:  # noqa: BLE001
        failures.append((net["name"], str(error)))
        log(out / "chain.log", f"FAILED: {error}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--nets", nargs="+", required=True)
    args = p.parse_args()
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    nets = {n["name"]: n for n in cfg["nets"]}
    failures, threads = [], []
    for i, name in enumerate(args.nets):
        th = threading.Thread(target=chain, args=(nets[name], cfg, failures))
        th.start()
        threads.append(th)
        time.sleep(cfg.get("stagger_s", 60) if i + 1 < len(args.nets) else 0)  # stagger loader start-up
    for th in threads:
        th.join()
    if failures:
        raise SystemExit(f"failed chains: {failures}")


if __name__ == "__main__":
    main()
