"""Decode the EARS speech WAVs once to float64 .npy (48 kHz, identical samples) for faster loading.

  python tools/cache_ears.py --ears F:\EARS --out D:\...\ears-npy
Only files the training sampler can draw (tasnet_data.SPEECH_PREFIXES / SPEECH_EXCLUDE) are cached.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aar_pilot.tasnet_data import SPEECH_EXCLUDE, SPEECH_PREFIXES, SPEECH_RATE  # noqa: E402

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--ears", type=Path, required=True)
p.add_argument("--out", type=Path, required=True)
args = p.parse_args()
n = 0
for path in sorted(args.ears.glob("*/*.wav")):
    if not path.name.startswith(SPEECH_PREFIXES) or path.name.endswith(SPEECH_EXCLUDE):
        continue
    dst = args.out / path.relative_to(args.ears).with_suffix(".npy")
    if dst.exists():
        continue
    info = sf.info(path)
    # float32 holds PCM_16/PCM_24/FLOAT samples exactly, at half the disk of float64
    dtype = "float32" if info.subtype in ("PCM_16", "PCM_24", "FLOAT") else "float64"
    audio, rate = sf.read(path, dtype=dtype)
    if rate != SPEECH_RATE or audio.ndim != 1:
        raise ValueError(f"unexpected EARS file {path}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".tmp.npy")
    np.save(tmp, audio)
    tmp.replace(dst)
    n += 1
print(f"cached {n} files into {args.out}")
