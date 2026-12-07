"""Evaluate the delivered AAR waveform on the undelayed acoustic clock."""
from __future__ import annotations

import numpy as np


def reinforce(direct: np.ndarray, estimates: np.ndarray, gains: tuple[float, float]) -> np.ndarray:
    if direct.ndim != 2 or direct.shape[1] != 2 or estimates.shape != (len(direct), 2, 2):
        raise ValueError("expected matching stereo direct and two binaural images")
    return direct + (gains[0] - 1.0) * estimates[:, 0] + (gains[1] - 1.0) * estimates[:, 1]


def delayed(audio: np.ndarray, delay: int) -> np.ndarray:
    if delay < 0:
        raise ValueError("negative delay")
    result = np.zeros_like(audio)
    if delay < len(audio):
        result[delay:] = audio[:len(audio) - delay]
    return result


def contrasts(proc: float, unproc: float, oracle0: float, oracle_d: float) -> dict:
    result = dict(B=proc-unproc, L_delay=oracle0-oracle_d, L_residual=oracle_d-proc)
    # A short sum/difference of float64 scores of order one.
    if not np.isclose(oracle0-unproc, sum(result.values()), rtol=0,
                      atol=16*np.finfo(np.float64).eps):
        raise ValueError("contrast closure failed")
    return result


def diagnostic_identity(aligned: np.ndarray, a: np.ndarray, b: np.ndarray, si_sdr,
                        sample_rate: int) -> dict:
    """Reference-only audit. Never changes labels, states, or evaluated audio."""
    def margin(x: np.ndarray, target: np.ndarray, other: np.ndarray) -> float:
        return float(np.mean([
            si_sdr(target[:, e], x[:, 0, e]) + si_sdr(other[:, e], x[:, 1, e])
            - si_sdr(target[:, e], x[:, 1, e]) - si_sdr(other[:, e], x[:, 0, e])
            for e in range(2)
        ]) / 2)

    global_margin = margin(aligned, a, b)
    windows = []
    for start in range(0, len(a) - sample_rate + 1, sample_rate):
        region = slice(start, start+sample_rate)
        if min(np.linalg.norm(a[region]), np.linalg.norm(b[region])) > 1e-8:
            windows.append(margin(aligned[region], a[region], b[region]))
    statuses = [v > 0 for v in windows if np.isfinite(v) and v != 0]
    return dict(reference_assignment_margin_db=global_margin,
                reference_assignment_correct=global_margin > 0,
                reference_window_margins_db=windows,
                reference_window_sign_changes=sum(a != b for a, b in zip(statuses, statuses[1:])))
