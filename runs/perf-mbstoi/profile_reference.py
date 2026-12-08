"""Profile one MBSTOI call on a real diagnostic-011 scene (read-only)."""
import cProfile
import pstats
import sys
import time

import numpy as np
import soundfile as sf

sys.path.insert(0, r"D:\brian\Python\jaes\tiresias_aar_benchmark\src")
from clarity.evaluator.mbstoi import mbstoi  # noqa: E402

scene = sys.argv[1]
a, fs = sf.read(scene + r"\source_A.wav", always_2d=True, dtype="float64")
x, _ = sf.read(scene + r"\mixture.wav", always_2d=True, dtype="float64")
print("samples", a.shape, fs)

t = time.perf_counter()
v = mbstoi(a[:, 0], a[:, 1], x[:, 0], x[:, 1], fs, 1)
print(f"value={v!r} wall={time.perf_counter() - t:.3f}s")

pr = cProfile.Profile()
pr.enable()
mbstoi(a[:, 0], a[:, 1], x[:, 0], x[:, 1], fs, 1)
pr.disable()
st = pstats.Stats(pr)
st.sort_stats("tottime").print_stats(15)
st.sort_stats("cumulative").print_stats(15)
