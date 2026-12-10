"""Throughput of reference vs fast MBSTOI with a process pool, as the jobs run it."""
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import soundfile as sf

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.resolve().parents[1] / "aar_pilot"))


def one(args):
    impl, ref_path, deg_path = args
    import numpy as np  # noqa: F401
    if impl == "ref":
        from clarity.evaluator.mbstoi import mbstoi as f
    else:
        from fast_mbstoi import mbstoi_fast as f
    a = sf.read(ref_path, always_2d=True, dtype="float64")[0]
    y = sf.read(deg_path, always_2d=True, dtype="float64")[0]
    return f(a[:, 0], a[:, 1], y[:, 0], y[:, 1], 44100, 1)


if __name__ == "__main__":
    root, workers, n = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    scenes = sorted(p for p in root.glob("b1-n64/scenes/*") if p.is_dir())
    tasks = []
    for sc in scenes:
        for y in ("mixture.wav", "ORACLE0.wav", "MASK/output.wav", "AUXIVA/output.wav"):
            tasks.append((str(sc / "source_A.wav"), str(sc / y)))
    tasks = tasks[:n]
    for impl in ("ref", "fast"):
        with ProcessPoolExecutor(workers) as ex:
            list(ex.map(one, [(impl, *tasks[0])] * workers))  # warm-up imports
            t = time.perf_counter()
            out = list(ex.map(one, [(impl, *x) for x in tasks]))
            dt = time.perf_counter() - t
        print(f"{impl:5s} workers={workers} calls={len(tasks)} wall={dt:.1f}s -> {len(tasks) / dt:.2f} calls/s", flush=True)
