"""--mbstoi numba must equal --mbstoi fast (|dQ| <= 1e-12) on real frozen scenes; also times both.

  python tools/check_numba_mbstoi.py --run <frozen run dir> [--cases 6]
Scores, per scene, UNPROC (mixture) and the AUXIVA/MASK reinforced outputs at the frozen gains.
"""
import argparse
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aar_pilot.fast_mbstoi import mbstoi_fast  # noqa: E402

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--run", type=Path, required=True)
p.add_argument("--cases", type=int, default=6)
args = p.parse_args()
rd = lambda f: sf.read(f, always_2d=True, dtype="float64")[0]
scenes = sorted(d for d in (args.run / "scenes").iterdir() if d.is_dir())[:args.cases]
w0 = rd(scenes[0] / "source_A.wav")[:3 * 44100]
mbstoi_fast(w0[:, 0], w0[:, 1], w0[:, 0], w0[:, 1], 44100, 1, engine="numba")  # JIT compile (cached on disk)
worst, times = 0.0, {"numpy": [], "numba": []}
for sc in scenes:
    a, x = rd(sc / "source_A.wav"), rd(sc / "mixture.wav")
    ys = [x] + [x + 2.1622776601683795 * rd(sc / m / "estimate_A.wav") for m in ("AUXIVA", "MASK")
                if (sc / m / "estimate_A.wav").exists()]
    for y in ys:
        q = {}
        for eng in ("numpy", "numba"):
            t0 = time.perf_counter()
            q[eng] = mbstoi_fast(a[:, 0], a[:, 1], y[:, 0], y[:, 1], 44100, 1, engine=eng)
            times[eng].append(time.perf_counter() - t0)
        worst = max(worst, abs(q["numpy"] - q["numba"]))
        print(f"{sc.name}: Q={q['numpy']:.15f} |dQ|={abs(q['numpy'] - q['numba']):.1e}", flush=True)
tn, tb = np.median(times["numpy"]), np.median(times["numba"])
print(f"calls={len(times['numpy'])} max|dQ|={worst:.1e} median s/call numpy={tn:.2f} numba={tb:.2f} x{tn / tb:.2f}")
if worst > 1e-12:
    raise SystemExit("numba MBSTOI differs from fast numpy")
