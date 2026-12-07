"""Read-only diagnostic controls for the causal AAR composition.

This module does not change the pilot, the official metric, the controller, or
any separator. It only recombines already-materialized clean images and
timelines to separate delay, gating, and estimator effects.
"""
from __future__ import annotations

import numpy as np

EPS = 1e-12


def ms_to_samples(delay_ms: float, sample_rate: int) -> int:
    """Convert a nominal delay in milliseconds to whole samples explicitly."""
    if delay_ms < 0:
        raise ValueError("delay must be non-negative")
    return int(round(delay_ms * sample_rate / 1000.0))


def shift(signal: np.ndarray, delay: int) -> np.ndarray:
    """Zero-pad the beginning of a signal along axis 0."""
    signal = np.asarray(signal)
    if delay < 0:
        raise ValueError("delay must be non-negative")
    if delay == 0:
        return signal.copy()
    output = np.zeros_like(signal)
    if delay < len(signal):
        output[delay:] = signal[: len(signal) - delay]
    return output


def reinforce(direct: np.ndarray, estimates: np.ndarray,
              gains: tuple[float, float]) -> np.ndarray:
    """Official composition: direct + (gA-1) * estimate_A + (gB-1) * estimate_B."""
    if direct.ndim != 2 or direct.shape[1] != 2 or estimates.shape != (len(direct), 2, 2):
        raise ValueError("expected matching stereo direct and two binaural images")
    return (direct + (gains[0] - 1.0) * estimates[:, 0]
            + (gains[1] - 1.0) * estimates[:, 1])


def oracle(direct: np.ndarray, source_a: np.ndarray, source_b: np.ndarray,
           gains: tuple[float, float], delay: int) -> np.ndarray:
    """Perfect separated images delayed as a whole, then composed."""
    return (direct + (gains[0] - 1.0) * shift(source_a, delay)
            + (gains[1] - 1.0) * shift(source_b, delay))


def gate_from_blocks(blocks: list[dict], n_samples: int) -> np.ndarray:
    """Boolean sample gate where the delivered method actually reinforced."""
    if n_samples < 0:
        raise ValueError("negative length")
    gate = np.zeros(n_samples, dtype=bool)
    for block in blocks:
        if not block.get("used_for_reinforcement"):
            continue
        start = max(0, int(block["emission_start"]))
        stop = min(n_samples, int(block["emission_stop_exclusive"]))
        if start < stop:
            gate[start:stop] = True
    return gate


def compose_scaled(direct: np.ndarray, source_a: np.ndarray, source_b: np.ndarray,
                   gains: tuple[float, float], delay: int,
                   scale: float) -> np.ndarray:
    """Scaled reinforcement: direct + scale * [(gA-1) sA_D + (gB-1) sB_D].

    ``scale=1`` is the official oracle composition; ``scale=0`` is the direct
    mixture. Relative gains between sources are preserved.
    """
    if scale < 0:
        raise ValueError("scale must be non-negative")
    return (direct + scale * ((gains[0] - 1.0) * shift(source_a, delay)
                              + (gains[1] - 1.0) * shift(source_b, delay)))


def levels(signal: np.ndarray) -> dict:
    """Peak/RMS levels and full-scale clipping risk for a stereo waveform."""
    signal = np.asarray(signal, dtype=float)
    peak = float(np.max(np.abs(signal)))
    rms = float(np.sqrt(np.mean(signal ** 2)))
    return {
        "peak": peak,
        "rms": rms,
        "peak_dbfs": float(20.0 * np.log10(peak + EPS)),
        "rms_dbfs": float(20.0 * np.log10(rms + EPS)),
        "fraction_abs_ge_1": float(np.mean(np.abs(signal) >= 1.0)),
        "fraction_abs_ge_0_999": float(np.mean(np.abs(signal) >= 0.999)),
    }


def best_energy_lag(reference: np.ndarray, output: np.ndarray,
                    max_lag: int) -> int:
    """Lag k in [0, max_lag] maximizing sum_n ref[n] * out[n+k] (energy-based).

    This is a deterministic alignment criterion that does not consult MBSTOI.
    """
    reference = np.asarray(reference, dtype=float)
    output = np.asarray(output, dtype=float)
    ref = np.mean(reference, axis=1)
    out = np.mean(output, axis=1)
    ref = ref - ref.mean()
    out = out - out.mean()
    n = len(ref)
    size = 1 << int(np.ceil(np.log2(2 * n)))
    spectrum = np.fft.rfft(ref, size) * np.conj(np.fft.rfft(out, size))
    correlation = np.fft.irfft(spectrum, size)
    lags = np.arange(0, max_lag + 1)
    values = correlation[(-lags) % size]
    return int(lags[np.argmax(values)])


def gated_oracle(direct: np.ndarray, source_a: np.ndarray, source_b: np.ndarray,
                 gains: tuple[float, float], delay: int,
                 gate: np.ndarray) -> np.ndarray:
    """Perfect separation enabled only on the same samples as the real method."""
    if gate.shape != (len(direct),):
        raise ValueError("gate must match the direct signal length")
    gate_2d = gate[:, None]
    return (direct + (gains[0] - 1.0) * gate_2d * shift(source_a, delay)
            + (gains[1] - 1.0) * gate_2d * shift(source_b, delay))


def decomposition(q_oracle_d: float, q_gated: float, q_proc: float) -> dict:
    """Split the residual into gating and estimator terms, with numerical closure."""
    q_oracle_d, q_gated, q_proc = float(q_oracle_d), float(q_gated), float(q_proc)
    result = {
        "L_gate": q_oracle_d - q_gated,
        "L_est": q_gated - q_proc,
        "L_residual": q_oracle_d - q_proc,
    }
    result["closure_error"] = (
        result["L_gate"] + result["L_est"] - result["L_residual"]
    )
    return result


def comb_response(frequencies_hz: np.ndarray, sample_rate: int, delay: int,
                  gain: float) -> np.ndarray:
    """Stationary response of direct + (gain-1) * delayed direct."""
    frequencies_hz = np.asarray(frequencies_hz, dtype=float)
    return 1.0 + (gain - 1.0) * np.exp(
        -2j * np.pi * frequencies_hz * delay / sample_rate
    )


def power_spectrum(signal: np.ndarray, sample_rate: int, n_fft: int = 512,
                   hop: int = 256) -> tuple[np.ndarray, np.ndarray]:
    """Mean one-sided power spectrum over Hann-windowed frames, per channel."""
    signal = np.asarray(signal, dtype=float)
    if signal.ndim == 1:
        signal = signal[:, None]
    if len(signal) < n_fft:
        raise ValueError("signal shorter than one frame")
    window = np.hanning(n_fft)[:, None]
    powers = []
    for start in range(0, len(signal) - n_fft + 1, hop):
        frame = signal[start:start + n_fft] * window
        powers.append(np.abs(np.fft.rfft(frame, axis=0)) ** 2)
    frequencies = np.fft.rfftfreq(n_fft, 1.0 / sample_rate)
    return np.mean(powers, axis=0), frequencies


def log_spectral_distance(reference: np.ndarray, output: np.ndarray,
                          sample_rate: int, n_fft: int = 512,
                          hop: int = 256) -> dict:
    """Frame-wise log-spectral distance (dB), excluding near-silent frames."""
    reference = np.asarray(reference, dtype=float)
    output = np.asarray(output, dtype=float)
    if reference.shape != output.shape or reference.ndim != 2:
        raise ValueError("expected matching [samples, channels] arrays")
    if len(reference) < n_fft:
        raise ValueError("signal shorter than one frame")
    window = np.hanning(n_fft)[:, None]
    differences = []
    for start in range(0, len(reference) - n_fft + 1, hop):
        ref = reference[start:start + n_fft] * window
        out = output[start:start + n_fft] * window
        ref_power = np.sum(ref ** 2, axis=1)
        if np.mean(ref_power) <= EPS:
            continue
        ref_mag = np.abs(np.fft.rfft(ref, axis=0))
        out_mag = np.abs(np.fft.rfft(out, axis=0))
        differences.append(20.0 * np.log10((ref_mag + EPS) / (out_mag + EPS)))
    if not differences:
        raise ValueError("no non-silent frames")
    values = np.sqrt(np.mean(np.square(np.stack(differences)), axis=(0, 1)))
    return {"left_db": float(values[0]), "right_db": float(values[1]),
            "mean_db": float(np.mean(values))}


def third_octave_centres(first_hz: float = 150.0, bands: int = 15) -> np.ndarray:
    return first_hz * 2.0 ** (np.arange(bands) / 3.0)


def band_means(values: np.ndarray, frequencies_hz: np.ndarray,
               centres_hz: np.ndarray) -> np.ndarray:
    """Mean of a spectrum inside approximate one-third-octave bands."""
    result = np.full(len(centres_hz), np.nan)
    for index, centre in enumerate(centres_hz):
        low, high = centre / 2.0 ** (1.0 / 6.0), centre * 2.0 ** (1.0 / 6.0)
        selected = (frequencies_hz >= low) & (frequencies_hz < high)
        if np.any(selected):
            result[index] = float(np.mean(values[selected]))
    return result
