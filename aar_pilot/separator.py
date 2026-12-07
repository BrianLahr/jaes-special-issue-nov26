"""Causal output adapter for the recovered 2026-12-03 engines."""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns

import numpy as np

RECOVERED = Path(__file__).resolve().parents[1] / "provenance" / "rtx-20261203"
sys.path.insert(0, str(RECOVERED))
from jaes_causal_separators import (  # noqa: E402
    OnlineAuxIVA, SpatialMask, StreamingConfig, assign_by_spatial_templates, hrir_templates,
)

CONFIG = StreamingConfig(n_fft=512, hop=256, sample_rate=44100)
# Frozen validation-002 values, defined per frame at the reference hop of 256 samples.
MASK_PARAMETERS = dict(sigma_ild_db=6.0, sigma_ipd_rad=0.9, temperature=1.0,
                       floor=0.03, smoothing=0.5)
IVA_PARAMETERS = dict(beta=0.98, update_every=4, warmup_frames=20)
REFERENCE_HOP = 256
SUPPORTED_FFT = (512, 256, 128, 64)


def make_config(n_fft: int) -> StreamingConfig:
    """50%-overlap configuration; n_fft=512 returns the frozen CONFIG unchanged."""
    if n_fft not in SUPPORTED_FFT:
        raise ValueError(f"unsupported FFT size {n_fft}; expected one of {SUPPORTED_FFT}")
    return CONFIG if n_fft == CONFIG.n_fft else StreamingConfig(
        n_fft=n_fft, hop=n_fft // 2, sample_rate=CONFIG.sample_rate)


def scaled_parameters(config: StreamingConfig = CONFIG) -> tuple[dict, dict]:
    """Rescale per-frame constants so that their durations in seconds are preserved.

    Recursive smoothers keep their time constant: c' = c ** (hop / REFERENCE_HOP).
    Frame counts scale by REFERENCE_HOP / hop. At hop 256 the frozen dictionaries are
    returned unchanged, so the validation-002 configuration is bit-identical.
    """
    if config.hop == REFERENCE_HOP:
        return dict(MASK_PARAMETERS), dict(IVA_PARAMETERS)
    if REFERENCE_HOP % config.hop:
        raise ValueError("hop must divide the reference hop")
    ratio = REFERENCE_HOP // config.hop
    mask = MASK_PARAMETERS | dict(smoothing=MASK_PARAMETERS["smoothing"] ** (1 / ratio))
    iva = dict(beta=IVA_PARAMETERS["beta"] ** (1 / ratio),
               update_every=IVA_PARAMETERS["update_every"] * ratio,
               warmup_frames=IVA_PARAMETERS["warmup_frames"] * ratio)
    return mask, iva


def sampled_hrir_templates(hrir_a, hrir_b, n_fft: int) -> tuple[np.ndarray, str]:
    """HRTF sampled on the n_fft bin grid.

    If every HRIR fits in n_fft samples this is exactly the frozen hrir_templates.
    Otherwise the full-length DTFT is evaluated on a finer power-of-two grid and
    decimated to the n_fft bins: no taps are discarded (equivalent to folding the
    HRIR modulo n_fft). The per-bin narrowband model is then only approximate.
    """
    longest = max(len(ear) for pair in (hrir_a, hrir_b) for ear in pair)
    if longest <= n_fft:
        return hrir_templates(hrir_a, hrir_b, n_fft), "exact_rfft"
    factor = 1 << int(np.ceil(np.log2(longest / n_fft)))
    fine = hrir_templates(hrir_a, hrir_b, n_fft * factor)
    return fine[:, ::factor, :].copy(), f"dtft_sampled_from_{n_fft * factor}_point_rfft"


MARGIN_DB = 1.0
CALIBRATION_SECONDS = 2.0
RECHECK_CONFIRM = 2  # consecutive confident disagreements before a label swap
KINDS = {
    "MASK": "complementary_binaural_source_estimates",
    "AUXIVA": "independent_binaural_source_estimates",
}


@dataclass
class Separation:
    objects: np.ndarray
    trace: list[dict]
    first_available_sample: int | None
    identity_decision: dict
    block_ms: np.ndarray
    rejected_updates: int
    delay_samples: int


def with_compute_slot(result: Separation, config: StreamingConfig = CONFIG,
                      drop_late: bool = True) -> Separation:
    """Reserve the hop after collection for computation; drop missed blocks.

    drop_late=False keeps late blocks (still flagged in the trace) so that the
    algorithmic result can be separated from Python timing on the workstation.
    """
    output = np.zeros_like(result.objects)
    trace = []
    first = None
    deadline_ms = 1000 * config.hop / config.sample_rate
    for block, elapsed in zip(result.trace, result.block_ms, strict=True):
        source_start = block["emission_start"]
        start = source_start + config.hop
        stop = min(start + config.hop, len(output))
        active = block["used_for_reinforcement"] and start < stop
        late = bool(active and elapsed > deadline_ms)
        keep = active and (not late or not drop_late)
        if keep:
            output[start:stop] = result.objects[source_start:source_start+stop-start]
            if first is None:
                first = start
        row = block | dict(compute_start=source_start, compute_deadline=start,
                           emission_start=start, emission_stop_exclusive=max(start, stop),
                           deadline_fallback=bool(late and drop_late),
                           used_for_reinforcement=bool(keep),
                           components_for_A_B=block["components_for_A_B"] if keep else None)
        if not drop_late:
            row["deadline_overrun_kept"] = late
        trace.append(row)
    return Separation(output, trace, first, result.identity_decision, result.block_ms,
                      result.rejected_updates, result.delay_samples+config.hop)


def separate(mixture: np.ndarray, templates: np.ndarray, method: str,
             config: StreamingConfig = CONFIG, calibration_seconds: float = CALIBRATION_SECONDS,
             recheck_seconds: float | None = None, recheck_confirm: int = RECHECK_CONFIRM
             ) -> Separation:
    """Run the existing engines without future data or access to clean references.

    The block ending at receive index e-1 can start playing at e in the
    idealized schedule. The engine emits nominal frame start e-N, so writes
    are scheduled N samples later, including the block collection time.
    Availability is recorded on the same clock as the unprocessed direct path.

    Identity safeguard (AuxIVA only, off by default): after calibration, every
    ``recheck_seconds`` (rounded up to a hop) the same template rule is applied
    to the current estimated mixing matrix. A confident assignment (margin >=
    MARGIN_DB) that differs from the current labels for ``recheck_confirm``
    consecutive checks swaps the labels from that block's emission on. An ambiguous
    or silent first decision is adopted at the first confident check. Only
    past mixture data and the measured HRIR templates are used.
    """
    if recheck_seconds is not None and (recheck_seconds <= 0 or recheck_confirm < 1):
        raise ValueError("recheck interval must be positive and confirmations >= 1")
    mixture = np.asarray(mixture, dtype=np.float64)
    if (mixture.ndim != 2 or mixture.shape[1] != 2 or not len(mixture)
            or not np.isfinite(mixture).all()):
        raise ValueError("expected finite nonempty binaural mixture")
    if calibration_seconds <= 0:
        raise ValueError("calibration must be positive")
    hop = config.hop
    calibration_end = int(np.ceil(calibration_seconds * config.sample_rate / hop)) * hop
    mask_parameters, iva_parameters = scaled_parameters(config)
    if method == "MASK":
        engine = SpatialMask(config, templates, **mask_parameters)
        order = (0, 1)
        decision = {"status": "template_order", "decision_sample": 0}
    elif method == "AUXIVA":
        engine = OnlineAuxIVA(config, **iva_parameters)
        order = None
        decision = {"status": "prefix_incomplete", "decision_sample": None}
    else:
        raise ValueError(f"unknown method: {method}")

    recheck_every = (None if recheck_seconds is None else
                     int(np.ceil(recheck_seconds * config.sample_rate / hop)) * hop)
    switches: list[dict] = []
    rechecks: list[dict] = []
    pending = checks = 0
    output = np.zeros((len(mixture), 2, 2), dtype=np.float64)
    first_available = None
    trace, times = [], []
    observed_nonzero = False
    for start in range(0, len(mixture), hop):
        end = start + hop
        actual_end = min(end, len(mixture))
        chunk = mixture[start:actual_end]
        block = np.pad(chunk, ((0, end - actual_end), (0, 0))) if actual_end < end else chunk
        tick = perf_counter_ns()
        images = engine.push(block)
        if method == "AUXIVA" and end <= calibration_end:
            observed_nonzero = observed_nonzero or bool(np.any(chunk))
            if end == calibration_end and actual_end == end:
                if observed_nonzero:
                    order, data = assign_by_spatial_templates(engine.mixing_matrix(), templates, MARGIN_DB)
                    decision.update(data, status="assigned" if order else "ambiguous")
                else:
                    decision["status"] = "silent_prefix"
                decision["decision_sample"] = end
        elif (method == "AUXIVA" and recheck_every and end > calibration_end
              and (end - calibration_end) % recheck_every == 0 and actual_end == end):
            labels, data = assign_by_spatial_templates(engine.mixing_matrix(), templates, MARGIN_DB)
            rechecks.append(dict(sample=end, proposed=labels, current=order,
                                 costs_dB=data.get("assignment_costs_dB_identity_swap"),
                                 margin_dB=data.get("margin_dB")))
            if labels is not None and labels != order:
                pending += 1
                if pending >= recheck_confirm:
                    switches.append(dict(sample=end, previous=order, new=labels,
                                         margin_dB=data["margin_dB"]))
                    order, pending = labels, 0
            else:
                pending = 0
            checks += 1
        stop = min(end + hop, len(mixture))
        nominal_start = start - config.delay_samples
        active = nominal_start >= 0 and order is not None and end < stop
        if active:
            if first_available is None:
                first_available = end
            output[end:stop] = images[:stop-end, order, :]
        times.append((perf_counter_ns() - tick) / 1e6)
        trace.append(dict(receive_start=start, receive_stop_exclusive=actual_end,
                          last_required_input_sample=end-1, emission_start=end,
                          nominal_start=nominal_start, nominal_stop_exclusive=nominal_start+hop,
                          emission_stop_exclusive=max(end, stop), used_for_reinforcement=active,
                          components_for_A_B=order if active else None))
    if not np.isfinite(output).all():
        raise ValueError("nonfinite separation output")
    if recheck_every is not None:
        decision = decision | dict(safeguard=dict(recheck_samples=recheck_every,
                                                  confirmations=recheck_confirm, checks=checks,
                                                  switches=switches, rechecks=rechecks))
    return Separation(output, trace, first_available, decision, np.asarray(times),
                      getattr(engine, "rejected_updates", 0), config.n_fft)


def wrong_template_direction(az_a: float, az_b: float, offset_deg: float, hrirs: dict) -> float:
    """Measured azimuth used for A's template: A moved ``offset_deg`` towards B."""
    if offset_deg == 0:
        return az_a
    if offset_deg < 0:
        raise ValueError("template offset is a magnitude; its sign is towards B by construction")
    towards_b = np.sign(((az_b - az_a + 180.0) % 360.0) - 180.0)
    if towards_b == 0:
        raise ValueError("A and B share a direction")
    request = ((az_a + towards_b * offset_deg + 180.0) % 360.0) - 180.0
    matches = [key for key in hrirs if abs(((key - request + 180.0) % 360.0) - 180.0) < 0.1]
    if len(matches) != 1:
        raise ValueError(f"no single measured HRIR at {request} degrees for the wrong template")
    return matches[0]


def infer_scene(directory: Path, metadata: dict, hrirs: dict, spatial: dict,
                method: str, config: StreamingConfig = CONFIG,
                calibration_seconds: float = CALIBRATION_SECONDS,
                recheck_seconds: float | None = None,
                template_offset_deg: float = 0.0) -> Separation:
    """Adapter intentionally opens only mixture.wav and uses measured head coordinates.

    ``template_offset_deg`` (diagnostic-009) builds the template of source A from the
    measured HRIR ``template_offset_deg`` degrees away from A *towards B* (a wrong
    look direction); the template of B and the scene are unchanged. 0 reproduces the
    frozen call bit for bit.
    """
    import soundfile as sf

    mixture, rate = sf.read(directory / "mixture.wav", dtype="float64", always_2d=True)
    if rate != config.sample_rate or metadata["receiver_indices_LR"] != spatial["receiver_indices_LR"]:
        raise ValueError("unexpected scene sample rate or receiver order")
    positions = {p["azimuth_deg"]: p["sofa_position_index"] for p in spatial["source_positions"]}
    a, b = metadata["head_relative_sources"]
    for source in (a, b):
        if positions[source["azimuth_deg"]] != source["sofa_position_index"]:
            raise ValueError("direction does not match frozen head-relative measurement index")
    template_a = wrong_template_direction(a["azimuth_deg"], b["azimuth_deg"], template_offset_deg, hrirs)
    templates, _ = sampled_hrir_templates(hrirs[template_a], hrirs[b["azimuth_deg"]],
                                          config.n_fft)
    if calibration_seconds == CALIBRATION_SECONDS and recheck_seconds is None:
        return separate(mixture, templates, method, config)  # frozen call, unchanged
    return separate(mixture, templates, method, config, calibration_seconds=calibration_seconds,
                    recheck_seconds=recheck_seconds)
