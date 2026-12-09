"""Passo zero: B do oráculo atrasado (só alvo, como ORACLE_D_A do 010) para D de 0 a 192 amostras.

Uso (na RTX, no ambiente com pyclarity e o repositório):
  python oracle_latency_sweep.py <raiz_com_cenas> <saida.json>
Procura recursivamente pastas com source_A.wav e mixture.wav (ex.: as 18 cenas do
validation-lowlat-64 ou as 162 do diagnostic-011). Mesma composição do 010:
y = x + lambda (g_A - 1) D_D(s_A), g_A = 10 dB, lambda = 1 (G = 10 dB) e 2 (G = 14,5 dB).
MBSTOI rápido do repositório (|dQ| <= 1e-15 do pyclarity).
"""
import json, sys
from pathlib import Path
import numpy as np, soundfile as sf
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from fast_mbstoi import mbstoi_fast as mbstoi
except ImportError:
    from clarity.evaluator.mbstoi import mbstoi
FS, GA = 44100, 10 ** (10 / 20)
DELAYS = (0, 4, 8, 16, 24, 32, 48, 64, 96, 128, 192)
rd = lambda p: sf.read(p, always_2d=True, dtype="float64")[0]
delay = lambda s, d: s if d == 0 else np.vstack([np.zeros((d, 2)), s[:-d]])
Q = lambda a, y: mbstoi(a[:, 0], a[:, 1], y[:, 0], y[:, 1], FS, 1)
root, out = Path(sys.argv[1]), Path(sys.argv[2])
rows = []
for sc in sorted(p.parent for p in root.rglob("source_A.wav") if (p.parent / "mixture.wav").exists()):
    a, x = rd(sc / "source_A.wav"), rd(sc / "mixture.wav")
    q0 = Q(a, x)
    for lam, g in ((1, 10.0), (2, 14.5)):
        for d in DELAYS:
            b = Q(a, x + lam * (GA - 1) * delay(a, d)) - q0
            rows.append(dict(scene=str(sc.relative_to(root)), G_dB=g, D=d, ms=1e3 * d / FS, B=b))
            print(f"{sc.name} G={g} D={d} B={b:+.4f}", flush=True)
    out.write_text(json.dumps(rows, indent=1))
for g in (10.0, 14.5):
    print(f"G={g} dB: " + "  ".join(f"D{d}={np.mean([r['B'] for r in rows if r['G_dB']==g and r['D']==d]):+.3f}" for d in DELAYS))
