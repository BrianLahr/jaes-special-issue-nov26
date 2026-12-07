"""Complementary STOI and spectral diagnostics for the frozen pilot.

Runs locally on the six balanced 60-degree validation cases. It reads only
already-materialized audio copied from the RTX run; it never runs a separator.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aar_pilot.diagnostics import (
    band_means,
    comb_response,
    gate_from_blocks,
    gated_oracle,
    log_spectral_distance,
    ms_to_samples,
    oracle,
    power_spectrum,
    shift,
    third_octave_centres,
)

NOMINAL_DELAYS_MS = (0.0, 0.5, 1.0, 2.0, 3.0, 4.0, 5.8, 8.0, 11.61, 17.415)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_audio(path: Path) -> np.ndarray:
    waveform, rate = sf.read(path, always_2d=True, dtype="float64")
    if rate != 44100 or waveform.shape[1] != 2 or not np.isfinite(waveform).all():
        raise ValueError(f"unexpected audio: {path}")
    return waveform


def stoi_ear(reference: np.ndarray, output: np.ndarray) -> float:
    from pystoi import stoi

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return float(stoi(np.asarray(reference, dtype=float),
                          np.asarray(output, dtype=float), 44100, extended=False))


def condition_scores(reference: np.ndarray, output: np.ndarray) -> dict:
    stoi_l = stoi_ear(reference[:, 0], output[:, 0])
    stoi_r = stoi_ear(reference[:, 1], output[:, 1])
    lsd = log_spectral_distance(reference, output, 44100, n_fft=2048, hop=512)
    return {
        "STOI_L": stoi_l,
        "STOI_R": stoi_r,
        "STOI_mean": float((stoi_l + stoi_r) / 2.0),
        "LSD_L_db": lsd["left_db"],
        "LSD_R_db": lsd["right_db"],
        "LSD_mean_db": lsd["mean_db"],
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError("no rows")
    fields = list(rows[0])
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main(args: argparse.Namespace) -> None:
    run = args.run.resolve()
    manifest = read_json(run / "manifest.json")
    if manifest["split"] != "validation" or len(manifest["cases"]) != 18:
        raise ValueError("expected frozen validation manifest")
    sweep_cases = sorted(
        (case for case in manifest["cases"]
         if case["separation_deg"] == args.sweep_degrees),
        key=lambda case: case["case_id"],
    )
    if len(sweep_cases) != 6:
        raise ValueError("expected six balanced sweep cases")

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output / "tables").mkdir(parents=True, exist_ok=True)
    audio_root = args.audio.resolve()

    condition_rows: list[dict] = []
    sweep_rows: list[dict] = []
    spectral_rows: list[dict] = []
    centres = third_octave_centres()

    for case in sweep_cases:
        case_id = case["case_id"]
        record = read_json(run / "records" / f"{case_id}.json")
        if record["status"] != "valid":
            raise ValueError(f"invalid record: {case_id}")
        gains = tuple(float(value) for value in case["gains"])
        delay = record["methods"]["MASK"]["delay_samples"]
        if record["methods"]["AUXIVA"]["delay_samples"] != delay:
            raise ValueError("methods do not share delay")

        scene = audio_root / case_id
        a = read_audio(scene / "source_A.wav")
        b = read_audio(scene / "source_B.wav")
        direct = read_audio(scene / "mixture.wav")
        if not np.array_equal(a + b, direct):
            raise ValueError(f"source images do not reconstruct direct: {case_id}")

        mask_output = read_audio(scene / "MASK" / "output.wav")
        auxiva_output = read_audio(scene / "AUXIVA" / "output.wav")
        mask_gate = gate_from_blocks(
            read_json(run / "scenes" / case_id / "MASK" / "timeline.json")["blocks"], len(a))
        auxiva_gate = gate_from_blocks(
            read_json(run / "scenes" / case_id / "AUXIVA" / "timeline.json")["blocks"], len(a))

        conditions = {
            "UNPROC": direct,
            "ORACLE0": oracle(direct, a, b, gains, 0),
            f"ORACLE_D_{delay}": oracle(direct, a, b, gains, delay),
            f"GATED_{delay}_MASK": gated_oracle(direct, a, b, gains, delay, mask_gate),
            f"GATED_{delay}_AUXIVA": gated_oracle(direct, a, b, gains, delay, auxiva_gate),
            "MASK": mask_output,
            "AUXIVA": auxiva_output,
            f"TARGET_ECHO_{delay}": a + (gains[0] - 1.0) * shift(a, delay),
            f"REINFORCE_A_ONLY_{delay}": direct + (gains[0] - 1.0) * shift(a, delay),
            f"REINFORCE_B_ONLY_{delay}": direct + (gains[1] - 1.0) * shift(b, delay),
        }
        for name, waveform in conditions.items():
            scores = condition_scores(a, waveform)
            condition_rows.append({
                "case_id": case_id, "dyad_index": case["dyad_index"],
                "separation_deg": case["separation_deg"], "side": case["side"],
                "condition": name, **scores,
            })

        for nominal_ms in NOMINAL_DELAYS_MS:
            sample_delay = ms_to_samples(nominal_ms, manifest["rate_hz"])
            echo = a + (gains[0] - 1.0) * shift(a, sample_delay)
            scores = condition_scores(a, echo)
            sweep_rows.append({
                "case_id": case_id, "dyad_index": case["dyad_index"], "side": case["side"],
                "nominal_ms": nominal_ms, "delay_samples": sample_delay,
                "effective_ms": 1000.0 * sample_delay / manifest["rate_hz"], **scores,
            })

        for sample_delay in (512, 768):
            echo = a + (gains[0] - 1.0) * shift(a, sample_delay)
            ref_power, frequencies = power_spectrum(a, 44100, n_fft=2048, hop=512)
            out_power, _ = power_spectrum(echo, 44100, n_fft=2048, hop=512)
            ratio = 10.0 * np.log10((out_power + 1e-12) / (ref_power + 1e-12))
            theory = 20.0 * np.log10(np.abs(
                comb_response(frequencies, 44100, sample_delay, gains[0])) + 1e-12)
            ratio_bands_l = band_means(ratio[:, 0], frequencies, centres)
            ratio_bands_r = band_means(ratio[:, 1], frequencies, centres)
            theory_bands = band_means(theory, frequencies, centres)
            for index, centre in enumerate(centres):
                spectral_rows.append({
                    "case_id": case_id, "dyad_index": case["dyad_index"],
                    "side": case["side"], "delay_samples": sample_delay,
                    "effective_ms": 1000.0 * sample_delay / manifest["rate_hz"],
                    "band_hz": float(centre),
                    "ratio_left_db": float(ratio_bands_l[index]),
                    "ratio_right_db": float(ratio_bands_r[index]),
                    "theory_db": float(theory_bands[index]),
                })

    write_csv(output / "tables" / "complementary.csv", condition_rows)
    write_csv(output / "tables" / "target_echo_sweep.csv", sweep_rows)
    write_csv(output / "tables" / "spectral_ltas.csv", spectral_rows)

    summary: dict[str, dict] = {}
    for name in sorted({row["condition"] for row in condition_rows}):
        selected = [row for row in condition_rows if row["condition"] == name]
        summary[name] = {
            key: float(np.mean([row[key] for row in selected]))
            for key in ("STOI_L", "STOI_R", "STOI_mean", "LSD_L_db", "LSD_R_db", "LSD_mean_db")
        }
    (output / "tables" / "complementary_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sweep-degrees", type=int, default=60)
    args = parser.parse_args()
    main(args)
