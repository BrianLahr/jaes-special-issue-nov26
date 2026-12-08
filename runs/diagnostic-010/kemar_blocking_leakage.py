"""How much 'physics' does u = h_R0*x_L - h_L0*x_R carry beyond x_L - x_R? (KEMAR, read-only)"""
import sys

import numpy as np

sys.path.insert(0, sys.argv[1])
from aar_pilot.train_tasnet import load_hrirs  # noqa: E402

hrirs = load_hrirs(sys.argv[2])
az = sorted(hrirs)
print("azimuths available:", len(az), az[:6], "...", az[-3:])
hl0, hr0 = (np.asarray(h, float) for h in hrirs[0.0])
print("HRIR length", hl0.size)
rel = np.linalg.norm(hl0 - hr0) / np.linalg.norm(hl0)
xc = np.correlate(hl0, hr0, "full")
print(f"0 deg: ||hL-hR||/||hL|| = {rel:.3f} ({20*np.log10(rel):.1f} dB); ITD lag = {np.argmax(xc) - (hl0.size - 1)} samples; "
      f"energy ratio L/R = {10*np.log10(np.sum(hl0**2)/np.sum(hr0**2)):+.2f} dB")
nf = 4096
HL0, HR0 = np.fft.rfft(hl0, nf), np.fft.rfft(hr0, nf)
f = np.fft.rfftfreq(nf, 1 / 44100)
band = (f > 200) & (f < 8000)
ild = 20 * np.log10(np.abs(HL0[band]) / np.abs(HR0[band]))
print(f"0 deg ILD over 0.2-8 kHz: median {np.median(ild):+.2f} dB, 95% range [{np.percentile(ild,2.5):+.2f}, {np.percentile(ild,97.5):+.2f}] dB")


def gain(tl, tr, kind):
    """Energy of the reference for a source with HRIR (tl, tr), relative to its left-ear energy (dB)."""
    TL, TR = np.fft.rfft(tl, nf), np.fft.rfft(tr, nf)
    U = HR0 * TL - HL0 * TR if kind == "hrir" else TL - TR
    ref = np.abs(TL) ** 2 * (np.abs(HR0) ** 2 if kind == "hrir" else 1)
    return 10 * np.log10(np.sum(np.abs(U[band]) ** 2) / np.sum(ref[band]))


print("\nenergy in reference relative to the source at the left ear (dB, 0.2-8 kHz):")
print(f"{'source az':>10} {'u (HRIR)':>10} {'xL-xR':>10}")
for a in (0.0, 2.0, 4.0, 5.0, 10.0, 20.0, -20.0, 60.0, -60.0, 120.0, -120.0):
    if a in hrirs:
        tl, tr = (np.asarray(h, float) for h in hrirs[a])
        print(f"{a:10.0f} {gain(tl, tr, 'hrir'):10.1f} {gain(tl, tr, 'diff'):10.1f}")
    else:
        print(f"{a:10.0f}   (no measured HRIR)")
