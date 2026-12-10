"""Train one diagnostic-013 net to a fixed epoch budget, then push its weights to GitHub.

For a machine the RTX-A cannot reach (RTX-B, laptop): the RTX-A pulls the branch and runs
inference and scoring. Idempotent: re-running resumes from last.pt and skips a finished net.

  python tools/train_and_push.py --net SMALL-RAW-L16 --branch exp/diagnostic-013-rtxb \
      --output D:\\...\\diagnostic-013\\SMALL-RAW-L16 --ears F:\\EARS --sofa F:\\MMHR-HRIR\\KEMAR_s.sofa
"""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
META = REPO / "runs" / "diagnostic-013" / "laptop" / "init" / "meta"
KEEP = ("best.pt", "last.pt", "log.csv", "config.json", "train_summary.json", "run_info.json")


def git(*a):
    print("git", *a, flush=True)
    subprocess.run(["git", *a], cwd=REPO, check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--net", required=True, help="name in runs/diagnostic-013/final_nets.json")
    p.add_argument("--branch", required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--ears", required=True)
    p.add_argument("--sofa", required=True)
    p.add_argument("--ears-cache", default=None)
    p.add_argument("--workers", type=int, default=max(2, min(20, (os.cpu_count() or 4) - 4)))
    p.add_argument("--grad-checkpoint", action="store_true")
    p.add_argument("--no-push", action="store_true")
    p.add_argument("--init-from", type=Path, default=None,
                   help="resume source (last.pt, best.pt, log.csv, config.json), copied once if --output has no last.pt")
    a = p.parse_args()

    cfg = json.loads((REPO / "runs" / "diagnostic-013" / "final_nets.json").read_text())
    net = {n["name"]: n for n in cfg["nets"]}[a.net]
    epochs = cfg["epochs"]
    a.output.mkdir(parents=True, exist_ok=True)
    if a.init_from and not (a.output / "last.pt").exists():
        for name in ("last.pt", "best.pt", "log.csv", "config.json"):
            shutil.copy2(a.init_from / name, a.output / name)
        print(f"resuming from {a.init_from}", flush=True)
    summary = a.output / "train_summary.json"
    done = summary.exists() and json.loads(summary.read_text())["state"]["epoch"] == epochs
    t0 = time.time()
    if not done:
        cmd = [sys.executable, str(REPO / "aar_pilot" / "train_tasnet.py"), "--variant", net["variant"],
               "--ears", a.ears, "--sofa", a.sofa,
               "--scenes-manifest", str(META / "scenes.json"),
               "--validation-run-manifest", str(META / "validation-lowlat-64-manifest.json"),
               "--output", str(a.output), "--target-jitter-deg", str(net.get("jitter_deg", 0.0)),
               "--win", str(net["win"]), "--stride", str(net["stride"]),
               "--max-epochs", str(epochs), "--no-early-stop", "--max-hours", "0",
               "--workers", str(a.workers)]
        if a.ears_cache:
            cmd += ["--ears-cache", a.ears_cache]
        if a.grad_checkpoint:
            cmd += ["--grad-checkpoint"]
        print(" ".join(cmd), flush=True)
        # The trainer and its DataLoader workers write to a file, never to the caller's pipe:
        # behind a PowerShell pipe (`*>&1 | Tee-Object`) the Windows worker spawn deadlocks.
        out = a.output / "train.out"
        print(f"training output -> {out}", flush=True)
        with out.open("ab") as f:
            subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                           env={**os.environ, "PYTHONUNBUFFERED": "1"})
    state = json.loads(summary.read_text())["state"]
    if state["epoch"] != epochs:
        raise SystemExit(f"{a.net} stopped at epoch {state['epoch']}, expected {epochs}")
    (a.output / "run_info.json").write_text(json.dumps(dict(
        net=a.net, host=socket.gethostname(), epochs=epochs, wall_s_this_call=time.time() - t0,
        commit=subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()),
        indent=1), encoding="utf-8")
    if a.no_push:
        return
    dest = REPO / "runs" / "diagnostic-013" / "trained" / a.net
    dest.mkdir(parents=True, exist_ok=True)
    for name in KEEP:
        if (a.output / name).exists():
            shutil.copy2(a.output / name, dest / name)
    git("add", "-f", "--", *[str(dest / n) for n in KEEP if (dest / n).exists()])
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=REPO).returncode != 0:  # rerun: already committed
        git("commit", "-m", f"diagnostic-013: {a.net} trained to {epochs} epochs on {socket.gethostname()}")
    for attempt in range(4):
        r = subprocess.run(["git", "push", "origin", f"HEAD:refs/heads/{a.branch}"], cwd=REPO,
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"})
        if r.returncode == 0:
            print(f"pushed {a.net} to {a.branch}", flush=True)
            return
        time.sleep(30 * 2 ** attempt)
    # Do not stop the remaining nets: the commit stays local and the next successful push carries it.
    print(f"WARNING: git push of {a.net} failed; weights are committed locally", flush=True)


if __name__ == "__main__":
    main()
