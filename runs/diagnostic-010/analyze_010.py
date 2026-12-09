import json, os, sys, numpy as np
R = sys.argv[1]; BASE = sys.argv[2] if len(sys.argv)>2 else 'small-raw'
models = [m for m in ['raw008','small-raw','small-ref','small-raw-jit4','small-ref-jit4','small-refmulti-jit4']]
def load(m, off):
    p = os.path.join(R, f'{m}-{off}-scores', 'scores.json')
    if not os.path.exists(p): return None
    rows = json.load(open(p))['rows']
    out = {}
    for r in rows:
        out[(r['condition'], r['lambda'], r['case_id'])] = r['B']
    return out
rng = np.random.default_rng(0)
def ci(x):
    b = [rng.choice(x, len(x)).mean() for _ in range(4000)]
    return np.percentile(b, [2.5, 97.5])
for off in ['d00','d04','d10']:
    print(f'=== offset {off}')
    base = load(BASE, off)
    for m in models:
        s = load(m, off)
        if s is None: continue
        for lam in [1.0, 2.0]:
            keys = sorted(k for k in s if k[0]=='NET' and k[1]==lam)
            x = np.array([s[k] for k in keys])
            o = np.array([s[('ORACLE_D_A',lam,k[2])] for k in keys])
            line = f'{m:22s} lam={lam} B={x.mean():+.4f} [{ci(x)[0]:+.3f},{ci(x)[1]:+.3f}] pos={int((x>0).sum())}/18 oracleD={o.mean():+.4f}'
            if m!=BASE:
                d = x - np.array([base[k] for k in keys]); c=ci(d)
                line += f'  d_vs_base={d.mean():+.4f} [{c[0]:+.4f},{c[1]:+.4f}] wins={int((d>0).sum())}/18'
            print(line)
