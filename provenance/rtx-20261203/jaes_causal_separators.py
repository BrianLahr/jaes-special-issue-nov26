"""Streaming spatial mask and online AuxIVA for two-ear, two-source signals.

The mask is supervised by the two measured HRIRs. AuxIVA uses only the
mixture for demixing, plus the same HRIRs to label its outputs at a declared
calibration boundary. Neither algorithm reads clean evaluation sources.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal.windows import hann
from scipy.special import expit


@dataclass(frozen=True)
class StreamingConfig:
    n_fft: int = 512
    hop: int = 256
    sample_rate: int = 44100

    def __post_init__(self) -> None:
        if self.n_fft != 2 * self.hop or self.n_fft < 4 or self.sample_rate <= 0:
            raise ValueError("require even FFT, 50% overlap and positive sample rate")

    @property
    def delay_samples(self) -> int:
        return self.n_fft - self.hop


class StreamingWOLA:
    def __init__(self, config: StreamingConfig):
        self.config = config
        self.window = np.sqrt(hann(config.n_fft, sym=False))
        self.history = np.zeros((config.n_fft - config.hop, 2))
        self.ola = np.zeros((config.n_fft, 2, 2))
        self.norm = np.zeros(config.n_fft)

    def push(self, block: np.ndarray) -> np.ndarray:
        block = np.asarray(block, dtype=np.float64)
        if block.shape != (self.config.hop, 2) or not np.isfinite(block).all():
            raise ValueError("expected finite (hop, 2) input block")
        frame = np.vstack((self.history, block))
        self.history = frame[self.config.hop:].copy()
        spectrum = np.fft.rfft(frame * self.window[:, None], axis=0)
        images = self.transform(spectrum)
        if images.shape != (self.config.n_fft // 2 + 1, 2, 2):
            raise ValueError("transform must return (frequency, component, ear)")
        time = np.fft.irfft(images, n=self.config.n_fft, axis=0)
        self.ola += time * self.window[:, None, None]
        self.norm += self.window ** 2
        out = self.ola[:self.config.hop].copy() / np.maximum(
            self.norm[:self.config.hop, None, None], 1e-12)
        self.ola[:-self.config.hop] = self.ola[self.config.hop:]
        self.ola[-self.config.hop:] = 0
        self.norm[:-self.config.hop] = self.norm[self.config.hop:]
        self.norm[-self.config.hop:] = 0
        return out

    def transform(self, spectrum: np.ndarray) -> np.ndarray:
        raise NotImplementedError


def hrir_templates(hrir_a: tuple[np.ndarray, np.ndarray],
                   hrir_b: tuple[np.ndarray, np.ndarray], n_fft: int) -> np.ndarray:
    if any(len(ear) > n_fft for pair in (hrir_a, hrir_b) for ear in pair):
        raise ValueError("HRIR longer than template FFT; explicit model change required")
    response = np.stack([
        np.stack((np.fft.rfft(left, n=n_fft), np.fft.rfft(right, n=n_fft)), axis=1)
        for left, right in (hrir_a, hrir_b)], axis=0)
    if response.shape != (2, n_fft // 2 + 1, 2):
        raise ValueError("expected two stereo HRIR templates")
    return response


class SpatialMask(StreamingWOLA):
    def __init__(self, config: StreamingConfig, templates: np.ndarray,
                 sigma_ild_db: float = 6.0, sigma_ipd_rad: float = 0.9,
                 temperature: float = 1.0, floor: float = 0.03,
                 smoothing: float = 0.5):
        super().__init__(config)
        if templates.shape != (2, config.n_fft // 2 + 1, 2):
            raise ValueError("invalid template shape")
        if (min(sigma_ild_db, sigma_ipd_rad, temperature) <= 0
                or not 0 <= floor < 0.5 or not 0 <= smoothing < 1):
            raise ValueError("invalid mask parameter")
        self.templates = templates
        self.sigma_ild_db, self.sigma_ipd_rad = sigma_ild_db, sigma_ipd_rad
        self.temperature, self.floor, self.smoothing = temperature, floor, smoothing
        self.previous = np.full(config.n_fft // 2 + 1, 0.5)
        frequencies = np.fft.rfftfreq(config.n_fft, 1 / config.sample_rate)
        self.ipd_weight = expit((1500 - frequencies) / 250)
        self.ild_weight = 1 - self.ipd_weight
        self.template_ild = 20 * np.log10((np.abs(templates[:, :, 0]) + 1e-12) /
                                        (np.abs(templates[:, :, 1]) + 1e-12))
        self.template_ipd = np.angle(templates[:, :, 0] * templates[:, :, 1].conj())
        powers = np.minimum(np.abs(templates[:, :, 0]), np.abs(templates[:, :, 1]))
        self.valid = np.all(powers > 1e-4 * powers.max(axis=1, keepdims=True), axis=0)

    def transform(self, spectrum: np.ndarray) -> np.ndarray:
        mag = np.abs(spectrum)
        ild = 20 * np.log10((mag[:, 0] + 1e-12) / (mag[:, 1] + 1e-12))
        ipd = np.angle(spectrum[:, 0] * spectrum[:, 1].conj())
        distance = (self.ild_weight[None, :] *
                    ((ild[None, :] - self.template_ild) / self.sigma_ild_db) ** 2 +
                    self.ipd_weight[None, :] *
                    2 * (1 - np.cos(ipd[None, :] - self.template_ipd)) /
                    self.sigma_ipd_rad ** 2)
        p_a = expit(np.clip((distance[1] - distance[0]) / self.temperature, -50, 50))
        unreliable = ((~self.valid) | (np.minimum(mag[:, 0], mag[:, 1]) <
                       0.005 * max(float(mag.max()), 1e-12)))
        p_a = self.smoothing * self.previous + (1 - self.smoothing) * p_a
        p_a[unreliable] = 0.5
        self.previous = p_a.copy()
        mask_a = self.floor + (1 - 2 * self.floor) * p_a
        return spectrum[:, None, :] * np.stack((mask_a, 1 - mask_a), axis=1)[:, :, None]


class OnlineAuxIVA(StreamingWOLA):
    def __init__(self, config: StreamingConfig, beta: float = 0.98,
                 update_every: int = 4, warmup_frames: int = 20):
        super().__init__(config)
        if not 0 < beta < 1 or update_every <= 0 or warmup_frames < 0:
            raise ValueError("invalid AuxIVA update parameters")
        self.beta, self.update_every, self.warmup_frames = beta, update_every, warmup_frames
        f = config.n_fft // 2 + 1
        self.W = np.broadcast_to(np.eye(2, dtype=complex), (f, 2, 2)).copy()
        self.V = np.broadcast_to(np.eye(2, dtype=complex) * 1e-3,
                                 (2, f, 2, 2)).copy()
        self.frames = 0
        self.rejected_updates = 0

    def transform(self, spectrum: np.ndarray) -> np.ndarray:
        x = spectrum
        y = np.einsum("fsm,fm->fs", self.W, x)
        radius = np.sqrt(np.mean(np.abs(y) ** 2, axis=0) + 1e-10)
        outer = np.einsum("fi,fj->fij", x, x.conj())
        self.V = self.beta * self.V + (1 - self.beta) * outer[None] / (2 * radius[:, None, None, None])
        self.frames += 1
        if self.frames >= self.warmup_frames and self.frames % self.update_every == 0:
            candidate = self.W.copy()
            try:
                for s in range(2):
                    covariance = self.V[s] + 1e-6 * np.eye(2)[None]
                    rhs = np.broadcast_to(np.eye(2)[s], (len(x), 2))
                    z = np.linalg.solve(candidate @ covariance, rhs[..., None])[..., 0]
                    size = np.sqrt(np.maximum(np.real(np.einsum(
                        "fi,fij,fj->f", z.conj(), covariance, z)), 1e-12))
                    candidate[:, s, :] = z.conj() / size[:, None]
                if not np.isfinite(candidate).all() or np.max(np.linalg.cond(candidate)) > 1e5:
                    raise np.linalg.LinAlgError("ill-conditioned AuxIVA filters")
                self.W = candidate
            except np.linalg.LinAlgError:
                self.rejected_updates += 1
        y = np.einsum("fsm,fm->fs", self.W, x)
        mixing = np.linalg.inv(self.W)
        return np.einsum("fms,fs->fsm", mixing, y)

    def mixing_matrix(self) -> np.ndarray:
        return np.linalg.inv(self.W)


def assign_by_spatial_templates(mixing: np.ndarray, templates: np.ndarray,
                                min_margin_db: float = 1.0) -> tuple[tuple[int, int] | None, dict]:
    """Label components using past estimated mixing vectors, never clean audio."""
    if mixing.shape != (templates.shape[1], 2, 2):
        raise ValueError("mixing and HRIR shapes differ")
    # Symmetric comparison of ear power ratios. Common source scaling cancels.
    energy = np.sum(np.abs(templates) ** 2, axis=(0, 2))
    weight = energy / max(float(energy.sum()), 1e-20)
    def lr(column: np.ndarray) -> float:
        left = float(np.sum(weight * np.abs(column[:, 0]) ** 2))
        right = float(np.sum(weight * np.abs(column[:, 1]) ** 2))
        return 10 * np.log10((left + 1e-20) / (right + 1e-20))
    expected = [lr(templates[s]) for s in range(2)]
    observed = [lr(mixing[:, :, s]) for s in range(2)]
    costs = [abs(observed[0] - expected[p[0]]) + abs(observed[1] - expected[p[1]])
             for p in ((0, 1), (1, 0))]
    choice = int(np.argmin(costs))
    margin = abs(costs[0] - costs[1])
    labels = ((0, 1), (1, 0))[choice]  # labels: component 0/1 -> A/B
    if not np.isfinite(costs).all() or margin < min_margin_db:
        labels = None
    return labels, {"expected_LR_dB_A_B": expected, "observed_LR_dB_component_0_1": observed,
                    "assignment_costs_dB_identity_swap": costs, "margin_dB": margin}


def stream(signal: np.ndarray, processor: StreamingWOLA,
           calibration_samples: int | None = None
           ) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    from time import perf_counter_ns

    signal = np.asarray(signal, dtype=np.float64)
    if signal.ndim != 2 or signal.shape[1] != 2 or not np.isfinite(signal).all():
        raise ValueError("expected finite stereo signal")
    hop, n_fft = processor.config.hop, processor.config.n_fft
    padded = np.pad(signal, ((0, (-len(signal)) % hop + n_fft), (0, 0)))
    output = []
    timing = []
    snapshot = None
    for start in range(0, len(padded), hop):
        tick = perf_counter_ns()
        output.append(processor.push(padded[start:start + hop]))
        timing.append((perf_counter_ns() - tick) / 1e6)
        if (calibration_samples is not None and snapshot is None
                and start + hop >= calibration_samples):
            if not isinstance(processor, OnlineAuxIVA):
                raise ValueError("calibration snapshot requires OnlineAuxIVA")
            snapshot = processor.mixing_matrix().copy()
    return np.concatenate(output), np.asarray(timing), snapshot
