"""Quick benchmark: do Numba / Dask (CPU) or Numba-CUDA / torch-CUDA (GPU) speed up MBSTOI?

What our jobs spend time on: the scoring jobs are ~all MBSTOI calls, and ~90% of one call is the
equalisation-cancellation (EC) grid search of ``aar_pilot/fast_mbstoi._ec_band`` (frames x 100 taus x
40 gammas per 1/3-octave band). Training is already PyTorch on the GPU, so Numba/Dask cannot help it.
This script times that hot kernel on realistic sizes (one 6 s scene) and checks that every variant
gives the same numbers as the current code (|diff| <= 1e-12, required by the score controls).

  python tools/accel_bench.py --cpu        # your PC: numpy (current) vs Numba (1 thread / all threads),
                                           # and pool throughput ProcessPool vs Dask (if installed)
  python tools/accel_bench.py --gpu        # RTX: numpy vs torch-CUDA (float64) vs Numba-CUDA (if installed)

Needs numpy + scipy; numba, dask[distributed], torch are each optional (the variant is skipped if absent).
pyclarity is NOT needed (only the EC kernel is timed).
"""
from __future__ import annotations

import argparse
import math
import os
import sys
import time
import types
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:  # fast_mbstoi imports pyclarity helpers at module level; _ec_band itself does not need them
    import clarity.evaluator.mbstoi.mbstoi_utils  # noqa: F401
    HAVE_CLARITY = True
except ImportError:
    HAVE_CLARITY = False
    stub = types.ModuleType("clarity.evaluator.mbstoi.mbstoi_utils")
    stub.remove_silent_frames = stub.stft = stub.thirdoct = None
    for name in ("clarity", "clarity.evaluator", "clarity.evaluator.mbstoi"):
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules["clarity.evaluator.mbstoi.mbstoi_utils"] = stub
from aar_pilot import fast_mbstoi  # noqa: E402

N_TAUS, N_GAMMAS, N_FRAMES, N_BANDS = 100, 40, 30, 15


# ------------------------------------------------------------------ inputs
def scene(seed: int = 0, seconds: float = 6.0, fs: int = 10_000):
    """Band-limited STFT columns of a synthetic binaural target + masker (MBSTOI's 10 kHz, 512-pt STFT)."""
    rng = np.random.default_rng(seed)
    n = int(seconds * fs)
    env = np.repeat(np.abs(rng.standard_normal(n // 800 + 1)), 800)[:n]   # syllable-like envelope
    s = rng.standard_normal(n) * env
    m = rng.standard_normal(n) * 0.5
    itd = 5
    xl, xr = s, np.roll(s, itd) * 0.8
    yl, yr = xl + m, xr + np.roll(m, -3) * 1.2
    hop, nfft = 128, 512
    win = np.hanning(256 + 2)[1:-1]
    frames = (len(xl) - 256) // hop
    def stft(v):
        idx = np.arange(256)[None, :] + hop * np.arange(frames)[:, None]
        return np.fft.rfft(v[idx] * win, nfft).T  # (bins, T)
    X = [stft(v) for v in (xl, xr, yl, yr)]
    # 15 third-octave bands from 150 Hz (bin width 10000/512 Hz), as the reference thirdoct()
    cf = 150 * 2 ** (np.arange(N_BANDS) / 3)
    edges = [(max(1, int(round(c * 2 ** (-1 / 6) / (fs / nfft)))), int(round(c * 2 ** (1 / 6) / (fs / nfft))))
             for c in cf]
    bands = [tuple(x[lo:max(hi, lo + 1)] for x in X) for lo, hi in edges]
    return bands, 2 * math.pi * cf


def ec_constants(gridcoarseness: int = 1):
    taus = np.linspace(-0.001, 0.001, N_TAUS)
    gammas = np.linspace(-20, 20, N_GAMMAS)
    sigma_epsilon = np.sqrt(2) * 1.5 * (1 + (abs(gammas) / 13) ** 1.6) / 20
    gammas = gammas / 20
    sigma_delta = np.sqrt(2) * 65e-6 * (1 + (abs(taus) / 1.6e-3))
    epsexp = np.exp(2 * np.log(10) ** 2 * sigma_epsilon ** 2)
    return taus, gammas, epsexp, sigma_delta, sigma_epsilon


# ------------------------------------------------------- variants of the EC search
def ec_numpy(bands, cf):
    c = ec_constants()
    return [fast_mbstoi._ec_band(*b, N_FRAMES, cf[i], *c) for i, b in enumerate(bands)]


def _parts_all(b, wc, taus, gammas, epsexp, sigma_delta, sigma_epsilon):
    """The cheap per-frame pieces (O(J x n)), exactly as fast_mbstoi; the O(J x taus x gammas)
    search is what the accelerated variants replace."""
    xl, xr, yl, yr = b
    lx = np.sum(np.conj(xl) * xl, axis=0).real; rx = np.sum(np.conj(xr) * xr, axis=0).real
    cx = np.sum(np.conj(xr) * xl, axis=0)
    ly = np.sum(np.conj(yl) * yl, axis=0).real; ry = np.sum(np.conj(yr) * yr, axis=0).real
    cy = np.sum(np.conj(yr) * yl, axis=0)
    W = fast_mbstoi._windows
    Lx, Rx, Ly, Ry = (W(v, N_FRAMES) for v in (lx, rx, ly, ry))
    Px, Py = W(cx, N_FRAMES), W(cy, N_FRAMES)
    g_pos, g_neg, g1, gm1 = 10.0 ** (2 * gammas), 10.0 ** (-2 * gammas), 10.0 ** gammas, 10.0 ** -gammas
    tau_ph, tau_ph2 = np.exp(-1j * wc * taus), np.exp(-1j * 2 * wc * taus)
    deltexp = np.exp(-2 * wc ** 2 * sigma_delta ** 2)
    epsdelexp = np.exp(0.5 * (np.log(10) ** 2 * sigma_epsilon[None, :] ** 2 - wc ** 2 * sigma_delta[:, None] ** 2))
    k1, k2 = -2.0 * g1 * epsdelexp, -2.0 * gm1 * epsdelexp

    def parts(L1, L2, R1, R2, r1, r2, s1, s2, q1, q2):
        first = ((g_pos * np.sum(L1 * L2, axis=1)[:, None] + g_neg * np.sum(R1 * R2, axis=1)[:, None]) * epsexp
                 + (np.sum(L1 * R2, axis=1) + np.sum(R1 * L2, axis=1))[:, None])
        a = np.real((np.sum(L1 * r1, axis=1) + np.sum(L2 * r2, axis=1))[:, None] * tau_ph)
        bb = np.real((np.sum(R1 * s1, axis=1) + np.sum(R2 * s2, axis=1))[:, None] * tau_ph)
        c0 = np.real(np.sum(q1 * np.conj(q2), axis=1))
        cc = 2.0 * (c0[:, None] + np.real(np.sum(q1 * q2, axis=1)[:, None] * tau_ph2) * deltexp)
        return first, a, bb, cc
    pxy = parts(Lx, Ly, Rx, Ry, Py, Px, Py, Px, Px, Py)
    pxx = parts(Lx, Lx, Rx, Rx, Px, Px, Px, Px, Px, Px)
    pyy = parts(Ly, Ly, Ry, Ry, Py, Py, Py, Py, Py, Py)
    return pxx, pyy, pxy, k1, k2


def _finish(pxx, pyy, pxy, k1, k2, t_sel, g_sel, pmax, bad):
    rows = np.arange(len(t_sel))
    point = lambda pp: pp[0][rows, g_sel] + pp[1][rows, t_sel] * k1[t_sel, g_sel] \
        + pp[2][rows, t_sel] * k2[t_sel, g_sel] + pp[3][rows, t_sel]
    with np.errstate(divide="ignore", invalid="ignore"):
        dd = point(pxy) / np.sqrt(point(pxx) * point(pyy))
    return np.where(bad, -1.0, dd), np.where(bad, 0.0, pmax)


def make_numba(parallel: bool):
    import numba

    @numba.njit(parallel=parallel, cache=True, fastmath=False)
    def search(fx, ax, bx, cx, fy, ay, by, cy, k1, k2):
        J, T, G = ax.shape[0], k1.shape[0], k1.shape[1]
        t_sel = np.zeros(J, np.int64); g_sel = np.zeros(J, np.int64)
        pmax = np.zeros(J); bad = np.zeros(J, np.bool_)
        for j in numba.prange(J):
            # rows with a zero |exx*eyy| are flagged bad (d = -1, p = 0), so their argmax is irrelevant;
            # elsewhere there is no 0/0 and "first maximum" matches numpy's argmax
            best_g, best_v, best_t_of_g, any_zero_min = 0, -np.inf, 0, False
            for g in range(G):
                bt, bv, mn = 0, -np.inf, np.inf
                for t in range(T):
                    exx = ((ax[j, t] * k1[t, g] + bx[j, t] * k2[t, g]) + fx[j, g]) + cx[j, t]
                    eyy = ((ay[j, t] * k1[t, g] + by[j, t] * k2[t, g]) + fy[j, g]) + cy[j, t]
                    prod = abs(exx * eyy)
                    if prod < mn:
                        mn = prod
                    if eyy != 0.0:
                        v = exx / eyy
                        if t == 0 or v > bv:
                            bt, bv = t, v
                if mn == 0.0:
                    any_zero_min = True
                if g == 0 or bv > best_v:
                    best_g, best_v, best_t_of_g = g, bv, bt
            t_sel[j], g_sel[j], pmax[j], bad[j] = best_t_of_g, best_g, best_v, any_zero_min
        return t_sel, g_sel, pmax, bad
    return search


def ec_with_search(bands, cf, search):
    c = ec_constants()
    out = []
    for i, b in enumerate(bands):
        pxx, pyy, pxy, k1, k2 = _parts_all(b, cf[i], *c)
        t_sel, g_sel, pmax, bad = search(*pxx, *pyy, k1, k2)
        out.append(_finish(pxx, pyy, pxy, k1, k2, np.asarray(t_sel), np.asarray(g_sel), np.asarray(pmax),
                           np.asarray(bad)))
    return out


def make_torch_search(device: str):
    import torch

    def search(fx, ax, bx, cx, fy, ay, by, cy, k1, k2):
        t = lambda v: torch.as_tensor(v, device=device, dtype=torch.float64)
        K1, K2 = t(k1)[None], t(k2)[None]
        def grid(f, a, b, c):
            return ((t(a)[:, :, None] * K1 + t(b)[:, :, None] * K2) + t(f)[:, None, :]) + t(c)[:, :, None]
        exx, eyy = grid(fx, ax, bx, cx), grid(fy, ay, by, cy)   # (J, T, G)
        bad = ~torch.all(torch.amin(torch.abs(exx * eyy), dim=1) != 0, dim=1)
        prop = exx / eyy
        tmp, idx1 = torch.max(prop, dim=1)                        # first max over taus
        pm, idx2 = torch.max(tmp, dim=1)
        t_sel = idx1.gather(1, idx2[:, None])[:, 0]
        if device == "cuda":
            torch.cuda.synchronize()
        return t_sel.cpu().numpy(), idx2.cpu().numpy(), pm.cpu().numpy(), bad.cpu().numpy()
    return search


def make_numba_cuda():
    from numba import cuda

    @cuda.jit
    def kernel(fx, ax, bx, cx, fy, ay, by, cy, k1, k2, best_t, best_v, zero_min):
        j, g = cuda.grid(2)
        if j >= ax.shape[0] or g >= k1.shape[1]:
            return
        bt, bv, mn = 0, -math.inf, math.inf
        for t in range(k1.shape[0]):
            exx = ((ax[j, t] * k1[t, g] + bx[j, t] * k2[t, g]) + fx[j, g]) + cx[j, t]
            eyy = ((ay[j, t] * k1[t, g] + by[j, t] * k2[t, g]) + fy[j, g]) + cy[j, t]
            p = abs(exx * eyy)
            if p < mn:
                mn = p
            if eyy != 0:
                v = exx / eyy
                if t == 0 or v > bv:
                    bt, bv = t, v
        best_t[j, g], best_v[j, g], zero_min[j, g] = bt, bv, mn == 0

    def search(fx, ax, bx, cx, fy, ay, by, cy, k1, k2):
        J, G = ax.shape[0], k1.shape[1]
        d = [cuda.to_device(np.ascontiguousarray(v)) for v in (fx, ax, bx, cx, fy, ay, by, cy, k1, k2)]
        bt, bv, zm = cuda.device_array((J, G), np.int64), cuda.device_array((J, G)), cuda.device_array((J, G), np.bool_)
        threads = (8, 32)
        kernel[((J + 7) // 8, (G + 31) // 32), threads](*d, bt, bv, zm)
        bt, bv, zm = bt.copy_to_host(), bv.copy_to_host(), zm.copy_to_host()
        g_sel = bv.argmax(axis=1)
        rows = np.arange(J)
        return bt[rows, g_sel], g_sel, bv[rows, g_sel], zm.any(axis=1)
    return search


# ------------------------------------------------------------------ harness
def timed(fn, repeats):
    fn()  # warm-up (JIT compile, CUDA context)
    ts = []
    for _ in range(repeats):
        t0 = time.perf_counter(); out = fn(); ts.append(time.perf_counter() - t0)
    return float(np.median(ts)), out


def max_diff(a, b):
    return max(float(np.nanmax(np.abs(np.nan_to_num(x[k]) - np.nan_to_num(y[k])))) for x, y in zip(a, b) for k in (0, 1))


def report(name, sec, base, diff):
    print(f"  {name:<34} {sec * 1e3:9.1f} ms   x{base / sec:6.2f}   max|diff| {diff:.1e}"
          f"{'' if diff <= 1e-12 else '   <-- NOT identical'}", flush=True)


def _one_call(seed):
    bands, cf = scene(seed)
    return ec_numpy(bands, cf)


def _one_call_numba(seed):
    bands, cf = scene(seed)
    return ec_with_search(bands, cf, make_numba(False))


def throughput(n_calls, workers):
    print(f"\nThroughput: {n_calls} independent scenes, {workers} workers (what a scoring job does)", flush=True)
    t0 = time.perf_counter()
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(_one_call, range(n_calls)))
    base = time.perf_counter() - t0
    print(f"  {'ProcessPool + numpy (current)':<34} {base:9.2f} s", flush=True)
    try:
        import numba  # noqa: F401
        t0 = time.perf_counter()
        with ProcessPoolExecutor(workers) as pool:
            list(pool.map(_one_call_numba, range(n_calls)))
        t = time.perf_counter() - t0
        print(f"  {'ProcessPool + Numba (1 thread each)':<34} {t:9.2f} s   x{base / t:5.2f}", flush=True)
    except ImportError:
        print("  numba not installed: skipped")
    try:
        import dask
        from dask.distributed import Client, LocalCluster
        with LocalCluster(n_workers=workers, threads_per_worker=1, processes=True, dashboard_address=None) as lc, \
                Client(lc) as client:
            client.gather(client.map(_one_call, range(workers)))  # warm-up workers
            t0 = time.perf_counter()
            client.gather(client.map(_one_call, range(n_calls), pure=False))
            t = time.perf_counter() - t0
        print(f"  {'Dask distributed + numpy':<34} {t:9.2f} s   x{base / t:5.2f}  (dask {dask.__version__})", flush=True)
    except ImportError:
        print("  dask[distributed] not installed: skipped (pip install \"dask[distributed]\")")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cpu", action="store_true")
    p.add_argument("--gpu", action="store_true")
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--calls", type=int, default=48, help="scenes for the throughput test")
    p.add_argument("--workers", type=int, default=max(1, min(16, (os.cpu_count() or 2) - 1)))
    args = p.parse_args()
    if not (args.cpu or args.gpu):
        args.cpu = True
    bands, cf = scene(0)
    J = bands[0][0].shape[1] - N_FRAMES + 1
    print(f"EC kernel of one 6 s scene: {N_BANDS} bands x {J} frames x {N_TAUS} taus x {N_GAMMAS} gammas "
          f"({N_BANDS * J * N_TAUS * N_GAMMAS / 1e6:.0f} M grid points); cpu_count={os.cpu_count()}", flush=True)
    base, ref = timed(lambda: ec_numpy(bands, cf), args.repeats)
    report("numpy, fast_mbstoi (current)", base, base, 0.0)
    if args.cpu:
        try:
            import numba
            for parallel in (False, True):
                s = make_numba(parallel)
                t, out = timed(lambda: ec_with_search(bands, cf, s), args.repeats)
                report(f"Numba njit{' parallel' if parallel else ''} ({numba.__version__})", t, base, max_diff(ref, out))
        except ImportError:
            print("  numba not installed: skipped (pip install numba)")
        throughput(args.calls, args.workers)
    if args.gpu:
        try:
            import torch
            if torch.cuda.is_available():
                s = make_torch_search("cuda")
                t, out = timed(lambda: ec_with_search(bands, cf, s), args.repeats)
                report(f"torch CUDA float64 ({torch.cuda.get_device_name(0)})", t, base, max_diff(ref, out))
            else:
                print("  torch has no CUDA here: skipped")
        except ImportError:
            print("  torch not installed: skipped")
        try:
            from numba import cuda
            if cuda.is_available():
                s = make_numba_cuda()
                t, out = timed(lambda: ec_with_search(bands, cf, s), args.repeats)
                report("Numba CUDA float64", t, base, max_diff(ref, out))
            else:
                print("  numba sees no CUDA GPU: skipped")
        except ImportError:
            print("  numba not installed: skipped (pip install numba)")
    print("\nNote: x = speed-up of the EC search over the current numpy code; it is ~90% of one MBSTOI call, "
          "so the whole-call gain is a bit smaller. Anything not 'identical' (<= 1e-12) cannot replace "
          "the current code without breaking the score controls.")


if __name__ == "__main__":
    main()
