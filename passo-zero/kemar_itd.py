"""ITD do KEMAR_s.sofa (MMHR-HRIR) no plano horizontal a 1,7 m, por azimute.

Uso: python kemar_itd.py F:\\MMHR-HRIR\\KEMAR_s.sofa kemar_itd.csv
ITD por dois métodos (atraso do máximo da correlação cruzada, banda larga e passa-baixa
de 1,5 kHz), com sobreamostragem 16x. Sinal positivo: o ouvido esquerdo recebe depois.
"""
import csv, sys
import h5py, numpy as np
from scipy.signal import butter, resample_poly, sosfiltfilt
FS, UP = 44100, 16
def lag(l, r):
    l, r = resample_poly(l, UP, 1), resample_poly(r, UP, 1)
    cc = np.correlate(l, r, "full"); m = len(r) - 1
    w = int(1.0e-3 * FS * UP)
    seg = cc[m - w:m + w + 1]
    return (np.argmax(np.abs(seg)) - w) / UP
with h5py.File(sys.argv[1], "r") as f:
    pos = np.asarray(f["SourcePosition"]); ir = np.asarray(f["Data.IR"])
    ears = np.squeeze(np.asarray(f["ReceiverPosition"]))
    L, R = int(np.argmax(ears[:, 1])), int(np.argmin(ears[:, 1]))
sel = np.flatnonzero((np.abs(pos[:, 1]) <= 0.1) & (np.abs(pos[:, 2] - 1.7) <= 0.05))
sos = butter(4, 1500, fs=FS, output="sos")
rows = []
for i in sorted(sel, key=lambda i: ((pos[i, 0] + 180) % 360) - 180):
    az = ((pos[i, 0] + 180) % 360) - 180
    hl, hr = ir[i, L], ir[i, R]
    bb = lag(hl, hr); lp = lag(sosfiltfilt(sos, hl), sosfiltfilt(sos, hr))
    rows.append((az, bb, 1e3 * bb / FS, lp, 1e3 * lp / FS))
with open(sys.argv[2], "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["az_deg", "itd_bb_samples", "itd_bb_ms", "itd_lp_samples", "itd_lp_ms"]); w.writerows(rows)
for r in rows:
    if r[0] in (0, 2, 4, 6, 10, 20, 30, 60, 90, 120, -10, -20, -90):
        print(f"az={r[0]:+6.1f}  ITD banda larga={r[1]:+6.2f} amostras ({r[2]:+.3f} ms)  <1,5 kHz={r[3]:+6.2f} ({r[4]:+.3f} ms)")
print("máximo |ITD| banda larga: %.2f amostras" % max(abs(r[1]) for r in rows))
