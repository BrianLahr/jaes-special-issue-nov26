"""Paired, causal single-scene preflight for STFT masking and online AuxIVA.

Only validation scenes are accepted. Both methods use the same stereo mixture,
N/H=512/256, common output delay, and 2-s evaluation burn-in. AuxIVA output
labels are fixed from the first 2 s of mixture-derived filters and known HRIRs;
clean sources are loaded only for scoring, never for adaptation or assignment.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import soundfile as sf

from jaes_causal_separators import (OnlineAuxIVA, SpatialMask, StreamingConfig,
                                    assign_by_spatial_templates, hrir_templates, stream)
import jaes_causal_separators
from jaes_kemar_60deg_sweep import horizontal_hrirs, matched_direction
from jaes_oracle_pilot import SOFA_RATE, checksum


def si_sdr(ref: np.ndarray, estimate: np.ndarray) -> float:
    ref, estimate = ref - np.mean(ref), estimate - np.mean(estimate)
    projection = np.dot(ref, estimate) / max(float(np.dot(ref, ref)), 1e-20) * ref
    error = estimate - projection
    return float(10 * np.log10((np.dot(projection, projection) + 1e-20) /
                               (np.dot(error, error) + 1e-20)))


def score(direct: np.ndarray, clean: np.ndarray, components: np.ndarray,
          component_for_source: tuple[int, int], start: int, stop: int,
          delay: int) -> dict:
    results = {}
    for source, idx in (("A", 0), ("B", 1)):
        earwise = []
        for ear in range(2):
            reference = clean[idx, start - delay:stop - delay, ear]
            baseline = direct[start - delay:stop - delay, ear]
            estimate = components[start:stop, component_for_source[idx], ear]
            input_score = si_sdr(reference, baseline)
            output_score = si_sdr(reference, estimate)
            earwise.append({"input_si_sdr_dB": input_score,
                            "output_si_sdr_dB": output_score,
                            "delta_si_sdr_dB": output_score - input_score})
        results[source] = {"L": earwise[0], "R": earwise[1]}
    return results


def run(render_dir: Path, sofa: Path, output: Path,
        config: StreamingConfig = StreamingConfig(),
        calibration_s: float = 2.0, edge_s: float = 0.1) -> dict:
    if output.exists():
        raise FileExistsError(f"output exists: {output}")
    render_info = json.loads((render_dir / "render.json").read_text(encoding="utf-8"))
    if not render_info["scene_id"].startswith("v2-validation-"):
        raise ValueError("preflight only accepts frozen validation scenes")
    sofa = sofa.resolve(strict=True)
    if checksum(sofa) != render_info["sofa_sha256"]:
        raise ValueError("SOFA differs from rendered scene")
    if render_info["sample_rate_hz"] != SOFA_RATE or config.sample_rate != SOFA_RATE:
        raise ValueError("sample rates differ")
    signals = {}
    for name in ("source_A", "source_B", "direct"):
        audio, rate = sf.read(render_dir / f"{name}.wav", dtype="float64", always_2d=True)
        if rate != SOFA_RATE or audio.shape != (render_info["samples_stereo"], 2):
            raise ValueError(f"unexpected WAV format: {name}")
        signals[name] = audio
    clean = np.stack((signals["source_A"], signals["source_B"]))
    direct = signals["direct"]
    if np.max(np.abs(clean.sum(axis=0) - direct)) > 2e-7:
        raise ValueError("recorded stereo mixture does not equal source sum")
    hrirs, spatial = horizontal_hrirs(sofa)
    if len(hrirs) != 180:
        raise ValueError("unexpected KEMAR coverage")
    a = matched_direction(render_info["source_A_deg"], hrirs)
    b = matched_direction(render_info["source_B_deg"], hrirs)
    templates = hrir_templates(hrirs[a], hrirs[b], config.n_fft)
    calibration_samples = int(np.ceil(calibration_s * SOFA_RATE / config.hop)) * config.hop
    if calibration_s <= 0 or edge_s < 0:
        raise ValueError("calibration must be positive; edge nonnegative")
    start = calibration_samples + config.delay_samples + round(edge_s * SOFA_RATE)
    stop = len(direct) + config.delay_samples - round(edge_s * SOFA_RATE)
    if stop - start < SOFA_RATE:
        raise ValueError("insufficient post-calibration audio for scoring")
    methods = {}
    engines = {"spatial_mask": SpatialMask(config, templates),
               "online_auxiva_ip": OnlineAuxIVA(config)}
    output.mkdir(parents=True)
    for method, engine in engines.items():
        components, times_ms, snapshot = stream(
            direct, engine, calibration_samples if method == "online_auxiva_ip" else None)
        reconstruction = float(np.max(np.abs(
            components.sum(axis=1)[start:stop] -
            direct[start - config.delay_samples:stop - config.delay_samples])))
        if reconstruction > 2e-7 or not np.isfinite(components).all():
            raise ValueError(f"{method}: reconstruction failure {reconstruction}")
        if method == "online_auxiva_ip":
            if snapshot is None:
                raise AssertionError("missing calibration snapshot")
            labels, identity = assign_by_spatial_templates(snapshot, templates)
            component_for_source = None if labels is None else (
                labels.index(0), labels.index(1))
        else:
            identity = {"component_0": "A", "component_1": "B",
                        "assignment": "HRIR-prototype mask, fixed before input"}
            component_for_source = (0, 1)
        row = {"component_for_source_A_B": component_for_source,
               "identity_diagnostic": identity,
               "scores": None if component_for_source is None else score(
                   direct, clean, components, component_for_source, start, stop,
                   config.delay_samples),
               "reconstruction_max_abs_error": reconstruction,
               "processing_ms_p50_p95_p99_max": [float(np.percentile(times_ms, p))
                                                  for p in (50, 95, 99, 100)],
               "hop_deadline_ms": config.hop * 1000 / SOFA_RATE,
               "overrun_fraction": float(np.mean(times_ms > config.hop * 1000 / SOFA_RATE)),
               "runtime_includes_setup": False}
        if method == "online_auxiva_ip":
            row["rejected_updates"] = engine.rejected_updates
            row["parameters"] = {"beta": engine.beta, "update_every": engine.update_every,
                                 "warmup_frames": engine.warmup_frames,
                                 "identity_min_margin_dB": 1.0}
        else:
            row["parameters"] = {"sigma_ild_db": engine.sigma_ild_db,
                                 "sigma_ipd_rad": engine.sigma_ipd_rad,
                                 "temperature": engine.temperature, "mask_floor": engine.floor,
                                 "smoothing": engine.smoothing}
        methods[method] = row
        sf.write(output / f"{method}_component_0.wav", components[:, 0],
                 SOFA_RATE, subtype="FLOAT")
        sf.write(output / f"{method}_component_1.wav", components[:, 1],
                 SOFA_RATE, subtype="FLOAT")
    result = {"input_render_sha256": checksum(render_dir / "render.json"),
              "input_wav_sha256": {name: checksum(render_dir / f"{name}.wav")
                                   for name in ("source_A", "source_B", "direct")},
              "implementation_sha256": {"engines": checksum(Path(jaes_causal_separators.__file__)),
                                        "runner": checksum(Path(__file__))},
              "sofa_sha256": checksum(sofa), "scene_id": render_info["scene_id"],
              "geometry_id": render_info["geometry_id"],
              "input_audio_samples": len(direct), "n_fft": config.n_fft,
              "hop": config.hop, "sample_rate_hz": SOFA_RATE,
              "streaming_delay_samples": config.delay_samples,
              "calibration_prefix_samples": calibration_samples,
              "scored_output_samples": [start, stop],
              "receiver_indices_LR": spatial["receiver_indices_LR"],
              "methods": methods,
              "limitations": "One validation preflight, no AAR output or moving head. "
                             "Mask uses known source HRIRs; AuxIVA is blind except HRIR-based "
                             "component labeling. Ambiguous labels have null target scores. "
                             "Block timings on this Python host do not prove real-time operation."}
    (output / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-dir", type=Path, required=True)
    p.add_argument("--sofa", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    result = run(args.render_dir, args.sofa, args.output)
    print(json.dumps({"output": str(args.output), "scene_id": result["scene_id"],
                      "identity_resolved": result["methods"]["online_auxiva_ip"]["scores"] is not None}),
          flush=True)


if __name__ == "__main__":
    main()
