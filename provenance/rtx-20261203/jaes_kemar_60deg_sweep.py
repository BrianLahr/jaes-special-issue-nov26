"""Render 2-degree, 60-degree-separated KEMAR oracle scenes for one speech pair.

This development sweep has a stationary head, a fixed controller yaw and no
source separation. Results are per-ear TIR and actual floating-point audio;
there is no intelligibility metric, moving head or GPU computation here.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import h5py
import numpy as np
import soundfile as sf

from jaes_geometry_audit import gaussian_gain_db, wrap
from jaes_oracle_pilot import (EXPECTED_KEMAR_MD5, SOFA_RATE, _attr_text,
                               _delayed_hrir, binaural_image, checksum,
                               choose_speech, excerpt, tir_per_ear)


def horizontal_hrirs(sofa: Path, distance_m: float = 1.7
                     ) -> tuple[dict[float, tuple[np.ndarray, np.ndarray]], dict]:
    """Read HRIRs once; retain relative delays across *all* selected angles.

    A single global delay origin avoids a different time origin for each pair.
    This reproduces the old two-angle pilot up to a common time shift.
    """
    if not np.isfinite(distance_m) or distance_m <= 0:
        raise ValueError("distance_m must be positive")
    with h5py.File(sofa, "r") as f:
        source = f["SourcePosition"]
        if "spherical" not in _attr_text(source.attrs.get("Type", "")).lower():
            raise ValueError("SOFA SourcePosition must be spherical")
        if "degree" not in _attr_text(source.attrs.get("Units", "")).lower():
            raise ValueError("SOFA SourcePosition must use degrees")
        positions = np.asarray(source, dtype=np.float64)
        if positions.ndim != 2 or positions.shape[1] < 3 or not np.isfinite(positions).all():
            raise ValueError("invalid source positions")
        selected = np.flatnonzero((np.abs(positions[:, 1]) <= 0.1)
                                  & (np.abs(positions[:, 2] - distance_m) <= 0.05))
        receiver = f["ReceiverPosition"]
        if "cartesian" not in _attr_text(receiver.attrs.get("Type", "")).lower():
            raise ValueError("SOFA ReceiverPosition must be Cartesian")
        ears = np.squeeze(np.asarray(receiver, dtype=np.float64))
        if ears.shape != (2, 3) or not np.isfinite(ears).all():
            raise ValueError("expected two finite ear receiver positions")
        left, right = int(np.argmax(ears[:, 1])), int(np.argmin(ears[:, 1]))
        if left == right or not ears[left, 1] > 0 > ears[right, 1]:
            raise ValueError("unable to identify L/R receivers")
        rates = np.asarray(f["Data.SamplingRate"], dtype=np.float64).ravel()
        if not len(rates) or not np.allclose(rates, SOFA_RATE):
            raise ValueError("expected 44.1 kHz SOFA")
        ir = f["Data.IR"]
        if ir.ndim != 3 or ir.shape[:2] != (len(positions), 2):
            raise ValueError("unexpected Data.IR dimensions")
        delays = np.zeros((len(selected), 2), dtype=np.float64)
        if "Data.Delay" in f:
            node = f["Data.Delay"]
            values = np.asarray(node, dtype=np.float64)
            if values.ndim != 2 or values.shape[1] != 2 or values.shape[0] not in (1, len(positions)):
                raise ValueError("unexpected SOFA Data.Delay dimensions")
            delays = values[np.zeros(len(selected), dtype=int) if len(values) == 1 else selected][:, [left, right]]
            units = _attr_text(node.attrs.get("Units", "samples")).lower()
            if "second" in units:
                delays *= SOFA_RATE
            elif "sample" not in units:
                raise ValueError(f"unrecognized SOFA delay unit: {units}")
            if not np.isfinite(delays).all():
                raise ValueError("nonfinite SOFA delays")
            delays -= delays.min()
        hrirs: dict[float, tuple[np.ndarray, np.ndarray]] = {}
        metadata = []
        for j, i in enumerate(selected):
            az = wrap(float(positions[i, 0]))
            if any(abs(wrap(other - az)) < 0.2 for other in hrirs):
                raise ValueError(f"duplicate measured horizontal azimuth: {az}")
            pair = tuple(_delayed_hrir(np.asarray(ir[i, ear, :], dtype=np.float64),
                                       float(delays[j, k]))
                         for k, ear in enumerate((left, right)))
            hrirs[az] = pair
            metadata.append({"azimuth_deg": az, "sofa_position_index": int(i),
                             "radius_m": float(positions[i, 2]),
                             "delay_samples_LR": delays[j].tolist()})
    return hrirs, {"receiver_indices_LR": [left, right],
                   "source_positions": sorted(metadata, key=lambda x: x["azimuth_deg"]),
                   "relative_delay_origin": "one global minimum over all horizontal positions"}


def matched_direction(request: float, available: dict[float, object]) -> float:
    matches = [key for key in available if abs(wrap(key - request)) < 0.1]
    if len(matches) != 1:
        raise ValueError(f"expected one measured HRIR at {request} degrees; found {len(matches)}")
    return matches[0]


def padded_images(speech_a: np.ndarray, speech_b: np.ndarray, scale_b: float,
                  hrir_a: tuple[np.ndarray, np.ndarray],
                  hrir_b: tuple[np.ndarray, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    a = binaural_image(speech_a, list(hrir_a))
    b = binaural_image(speech_b * scale_b, list(hrir_b))
    length = max(len(a), len(b))
    return tuple(np.pad(image, ((0, length - len(image)), (0, 0)))
                 for image in (a, b))


def run(args: argparse.Namespace) -> dict:
    if args.speaker_a == args.speaker_b or not np.isfinite(args.seconds) or args.seconds <= 0:
        raise ValueError("choose two distinct speakers and positive duration")
    if not np.isfinite(args.yaw_deg) or not np.isfinite(args.signed_separation_deg):
        raise ValueError("nonfinite angle")
    if not np.isclose(abs(args.signed_separation_deg), 60.0, atol=1e-9):
        raise ValueError("this sweep requires a signed separation of +60 or -60 degrees")
    if not args.sigmas or len(set(args.sigmas)) != len(args.sigmas):
        raise ValueError("sigma values must be present and unique")
    if not all(np.isfinite(s) and s > 0 for s in args.sigmas):
        raise ValueError("sigma values must be positive and finite")
    if not np.isfinite(args.maximum_db) or args.maximum_db < 0:
        raise ValueError("invalid maximum gain")
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    sofa = args.sofa.resolve(strict=True)
    if checksum(sofa, "md5") != EXPECTED_KEMAR_MD5:
        raise ValueError("KEMAR_s.sofa is not the verified version 1.3.1 file")
    source_paths = [choose_speech(args.ears_root, name, args.seconds)
                    for name in (args.speaker_a, args.speaker_b)]
    speech_a, speech_b = (excerpt(p, args.seconds) for p in source_paths)
    rms_a, rms_b = (float(np.sqrt(np.mean(x * x))) for x in (speech_a, speech_b))
    if min(rms_a, rms_b) <= 1e-5:
        raise ValueError("low-energy speech input")
    scale_b = rms_a / rms_b  # Fixed for the whole sweep, before any HRIR.
    hrirs, positions_meta = horizontal_hrirs(sofa, args.distance_m)
    if len(hrirs) != 180:
        raise ValueError(f"expected 180 measured horizontal angles, found {len(hrirs)}")
    angles_a = sorted(hrirs) if args.azimuths_a is None else [
        matched_direction(az, hrirs) for az in args.azimuths_a]
    if not angles_a or len(set(angles_a)) != len(angles_a):
        raise ValueError("A azimuths must be nonempty and unique")
    anchors = {matched_direction(az, hrirs) for az in args.save_azimuths_a}
    if not anchors.issubset(angles_a):
        raise ValueError("saved azimuths must also appear among the evaluated A azimuths")
    rows = []
    output.mkdir(parents=True)
    for count, az_a in enumerate(angles_a, start=1):
        az_b = matched_direction(wrap(az_a - args.signed_separation_deg), hrirs)
        if az_a == az_b:
            raise ValueError("sources cannot coincide")
        a, b = padded_images(speech_a, speech_b, scale_b, hrirs[az_a], hrirs[az_b])
        direct = a + b
        base_l, base_r = tir_per_ear(a, b)
        is_anchor = az_a in anchors
        if is_anchor:
            label = f"A_{az_a:+04.0f}_B_{az_b:+04.0f}".replace("+", "p").replace("-", "m")
            scene_dir = output / "audio_checks" / label
            scene_dir.mkdir(parents=True)
            for name, waveform in (("source_A.wav", a), ("source_B.wav", b),
                                   ("direct.wav", direct)):
                sf.write(scene_dir / name, waveform, SOFA_RATE, subtype="FLOAT")
        for sigma in args.sigmas:
            ga_db = gaussian_gain_db(az_a, args.yaw_deg, sigma, args.maximum_db)
            gb_db = gaussian_gain_db(az_b, args.yaw_deg, sigma, args.maximum_db)
            ga, gb = (10 ** (db / 20) for db in (ga_db, gb_db))
            oracle = ga * a + gb * b
            rows.append({"source_A_deg": az_a, "source_B_deg": az_b,
                         "signed_separation_deg": args.signed_separation_deg,
                         "yaw_deg": args.yaw_deg, "sigma_deg": sigma,
                         "gain_A_dB": ga_db, "gain_B_dB": gb_db,
                         "unproc_TIR_dB_L": base_l, "unproc_TIR_dB_R": base_r,
                         "oracle_TIR_dB_L": base_l + ga_db - gb_db,
                         "oracle_TIR_dB_R": base_r + ga_db - gb_db,
                         "delta_TIR_dB": ga_db - gb_db,
                         "peak_direct": float(np.max(np.abs(direct))),
                         "peak_oracle": float(np.max(np.abs(oracle)))})
            if is_anchor:
                token = f"{sigma:g}".replace(".", "p")
                sf.write(scene_dir / f"oracle_sigma_{token}.wav", oracle,
                         SOFA_RATE, subtype="FLOAT")
        if count % 30 == 0 or count == len(angles_a):
            print(f"{count}/{len(angles_a)} positions rendered", flush=True)
    with (output / "results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report = {"condition": "UNPROC_vs_ORACLE0_stationary_60deg_sweep",
              "sofa": str(sofa), "sofa_sha256": checksum(sofa),
              "ears_root": str(args.ears_root.resolve()),
              "input_A": str(source_paths[0].resolve()), "input_B": str(source_paths[1].resolve()),
              "input_A_sha256": checksum(source_paths[0]),
              "input_B_sha256": checksum(source_paths[1]),
              "speaker_A": args.speaker_a, "speaker_B": args.speaker_b,
              "seconds_speech": args.seconds, "sample_rate_hz": SOFA_RATE,
              "B_level_scale": scale_b, "yaw_deg": args.yaw_deg,
              "signed_separation_deg": args.signed_separation_deg,
              "sigmas_deg": args.sigmas, "maximum_gain_db": args.maximum_db,
              "tested_A_azimuths_deg": angles_a,
              "saved_audio_A_azimuths_deg": sorted(anchors),
              "sofa_horizontal_positions": positions_meta,
              "rows": len(rows),
              "limitations": "One speech pair, stationary KEMAR ear receivers and oracle sources. "
                             "No separator, moving-head acoustics or intelligibility assessment. "
                             "Float WAVs are not normalized for playback."}
    (output / "run.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                      encoding="utf-8")
    print(json.dumps({"output": str(output), "rows": len(rows),
                      "angles": len(angles_a)}), flush=True)
    return report


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ears-root", type=Path, required=True)
    p.add_argument("--sofa", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--speaker-a", default="p001")
    p.add_argument("--speaker-b", default="p002")
    p.add_argument("--seconds", type=float, default=6.0)
    p.add_argument("--distance-m", type=float, default=1.7)
    p.add_argument("--signed-separation-deg", type=float, default=60.0,
                   help="positive: B is 60 degrees clockwise from A; negative: mirrored")
    p.add_argument("--yaw-deg", type=float, default=0.0,
                   help="fixed head-forward gain direction; no head motion")
    p.add_argument("--sigmas", nargs="+", type=float, default=[5, 10, 20, 30, 45, 60, 90])
    p.add_argument("--maximum-db", type=float, default=10.0)
    p.add_argument("--azimuths-a", nargs="+", type=float,
                   help="optional subset for a small preflight; default: all 180")
    p.add_argument("--save-azimuths-a", nargs="*", type=float, default=[30],
                   help="save float WAVs for these A positions; CSV covers every tested position")
    run(p.parse_args())


if __name__ == "__main__":
    main()
