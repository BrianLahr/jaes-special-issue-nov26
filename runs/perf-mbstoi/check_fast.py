"""Compare fast_mbstoi with clarity's mbstoi on real diagnostic-011 scenes (read-only)."""
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "aar_pilot"))
from clarity.evaluator.mbstoi import mbstoi  # noqa: E402
from fast_mbstoi import mbstoi_fast  # noqa: E402

root = Path(sys.argv[1])
n_scenes = int(sys.argv[2])
scenes = sorted(p for p in (root).glob("b*-n*/scenes/*") if p.is_dir())
rng = np.random.default_rng(0)
scenes = [scenes[i] for i in rng.choice(len(scenes), n_scenes, replace=False)]
rd = lambda p: sf.read(p, always_2d=True, dtype="float64")[0]
diffs, t_ref, t_fast = [], 0.0, 0.0
for sc in scenes:
    a = rd(sc / "source_A.wav")
    x = rd(sc / "mixture.wav")
    cands = {"mixture": x, "ORACLE0": rd(sc / "ORACLE0.wav")}
    for f in sc.glob("ORACLE_D_*.wav"):
        cands[f.stem] = rd(f)
    for m in ("MASK", "AUXIVA"):
        est = rd(sc / m / "estimate_A.wav")
        cands[m + "_reinf"] = x + 2.1622776601683795 * est
        cands[m + "_only"] = est
    for name, y in cands.items():
        t = time.perf_counter(); r = mbstoi(a[:, 0], a[:, 1], y[:, 0], y[:, 1], 44100, 1); t_ref += time.perf_counter() - t
        t = time.perf_counter(); f = mbstoi_fast(a[:, 0], a[:, 1], y[:, 0], y[:, 1], 44100, 1); t_fast += time.perf_counter() - t
        diffs.append(abs(r - f))
        print(f"{sc.parent.parent.name}/{sc.name:16s} {name:14s} ref={r:.15f} fast={f:.15f} diff={r - f:+.2e}", flush=True)
print(f"calls={len(diffs)} max|diff|={max(diffs):.3e} exact={sum(d == 0 for d in diffs)}")
print(f"ref {t_ref / len(diffs):.3f} s/call, fast {t_fast / len(diffs):.3f} s/call, speedup {t_ref / t_fast:.1f}x")
