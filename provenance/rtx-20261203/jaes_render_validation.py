"""Render one frozen validation scene at one measured KEMAR geometry.

Write the acoustic input and both clean binaural contributions. Reverse the
speaker and geometry labels internally and verify the physical mixture is
unchanged. This is an offline data-path check, not separator evaluation.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import soundfile as sf

from jaes_kemar_60deg_sweep import horizontal_hrirs, matched_direction
from jaes_oracle_pilot import SOFA_RATE, SPEECH_RATE, binaural_image, checksum, excerpt
from jaes_scene_quality import manifest_check


def checked_json(path: Path, expected_hash: str | None = None) -> dict:
    path = path.resolve(strict=True)
    if expected_hash is not None and checksum(path) != expected_hash:
        raise ValueError(f"file hash changed: {path}")
    report = json.loads(path.read_text(encoding="utf-8"))
    digest = report.get("sha256_without_self_hash")
    content = {key: value for key, value in report.items()
               if key != "sha256_without_self_hash"}
    if digest != hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest():
        raise ValueError(f"protocol contents changed: {path}")
    return report


def read_selected_csv(path: Path, expected_hash: str, key: str, value: str) -> dict:
    if checksum(path.resolve(strict=True)) != expected_hash:
        raise ValueError(f"geometry table hash changed: {path}")
    with path.open(newline="", encoding="utf-8") as stream:
        matches = [row for row in csv.DictReader(stream) if row[key] == value]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one geometry {value}, found {len(matches)}")
    return matches[0]


def load_scaled(source: dict, gain: float, root: Path, seconds: float,
                target_rms: float) -> np.ndarray:
    path = (root / source["relative_path"]).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError("source path outside EARS root")
    if checksum(path) != source["sha256"]:
        raise ValueError(f"source changed: {path}")
    info = sf.info(path)
    frames = round(seconds * SPEECH_RATE)
    if (info.channels != 1 or info.samplerate != SPEECH_RATE
            or source["frames_48k"] != frames
            or (info.frames - frames) // 2 != source["start_frame_48k"]):
        raise ValueError(f"source excerpt changed: {path}")
    audio = excerpt(path, seconds)
    rms = float(np.sqrt(np.mean(np.square(audio, dtype=np.float64))))
    if (not np.isfinite(gain) or gain <= 0
            or not np.isclose(rms, source["rms_after_resampling"], rtol=1e-10, atol=1e-12)
            or not np.isclose(rms * gain, target_rms, rtol=1e-10, atol=1e-12)):
        raise ValueError(f"source gain or RMS changed: {path}")
    return audio * gain


def render_pair(a: np.ndarray, b: np.ndarray, hrir_a: tuple,
                hrir_b: tuple) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if a.ndim != 1 or b.ndim != 1 or len(a) != len(b):
        raise ValueError("sources must be aligned mono arrays")
    image_a = binaural_image(a, list(hrir_a))
    image_b = binaural_image(b, list(hrir_b))
    n = max(len(image_a), len(image_b))
    image_a = np.pad(image_a, ((0, n - len(image_a)), (0, 0)))
    image_b = np.pad(image_b, ((0, n - len(image_b)), (0, 0)))
    return image_a, image_b, image_a + image_b


def run(manifest_path: Path, protocol_path: Path, ears_root: Path, sofa: Path,
        scene_id: str, geometry_id: str, output: Path,
        geometry_table: str = "main",
        geometry_lookup: dict[str, dict] | None = None) -> dict:
    if output.exists():
        raise FileExistsError(f"output exists: {output}")
    manifest_path = manifest_path.resolve(strict=True)
    report = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_check(report)
    protocol = checked_json(protocol_path)
    if checksum(manifest_path) != protocol["scene_manifest_sha256"]:
        raise ValueError("scene manifest differs from geometry protocol")
    sofa = sofa.resolve(strict=True)
    if checksum(sofa) != protocol["sofa_sha256"]:
        raise ValueError("SOFA differs from geometry protocol")
    root = ears_root.resolve(strict=True)
    if str(root).casefold() != report["summary"]["ears_root"].casefold():
        raise ValueError("EARS root differs from scene manifest")
    scenes = {s["id"]: s for s in report["scenes"]}
    if scene_id not in scenes or scenes[scene_id]["split"] != "validation":
        raise ValueError("choose a scene in the validation split")
    scene = scenes[scene_id]
    inverse_id = f"v2-validation-{scene['speaker_B']}-{scene['speaker_A']}"
    reverse = scenes[inverse_id]
    if geometry_table not in ("main", "all"):
        raise ValueError("geometry_table must be main or all")
    table_name = ("main_geometry_grid.csv" if geometry_table == "main"
                  else "all_measured_pairs.csv")
    table_digest = (protocol["main_geometry_grid_sha256"] if geometry_table == "main"
                    else protocol["all_measured_pairs_sha256"])
    geometry_csv = protocol_path.parent / table_name
    if geometry_lookup is None:
        row = read_selected_csv(geometry_csv, table_digest, "geometry_id", geometry_id)
        reverse_row = read_selected_csv(geometry_csv, table_digest,
                                        "geometry_id", row["target_swap_geometry_id"])
    else:
        # The batch runner checks the CSV digest before constructing this map.
        row = geometry_lookup[geometry_id]
        reverse_row = geometry_lookup[row["target_swap_geometry_id"]]
    az_a, az_b = float(row["source_A_deg"]), float(row["source_B_deg"])
    if (float(reverse_row["source_A_deg"]), float(reverse_row["source_B_deg"])) != (az_b, az_a):
        raise ValueError("inverse geometry does not exchange measured directions")
    if (reverse["source_A"] != scene["source_B"]
            or reverse["source_B"] != scene["source_A"]
            or reverse["source_A_scale_linear"] != scene["source_B_scale_linear"]
            or reverse["source_B_scale_linear"] != scene["source_A_scale_linear"]):
        raise ValueError("inverse scene does not exchange the same physical sources")
    seconds = report["summary"]["seconds"]
    target_rms = report["summary"]["target_source_rms_after_resampling"]
    a = load_scaled(scene["source_A"], scene["source_A_scale_linear"],
                    root, seconds, target_rms)
    b = load_scaled(scene["source_B"], scene["source_B_scale_linear"],
                    root, seconds, target_rms)
    hrirs, spatial = horizontal_hrirs(sofa, protocol["distance_m"])
    if len(hrirs) != 180:
        raise ValueError("expected 180 measured KEMAR directions")
    az_a = matched_direction(az_a, hrirs)
    az_b = matched_direction(az_b, hrirs)
    image_a, image_b, direct = render_pair(a, b, hrirs[az_a], hrirs[az_b])
    _, _, inverse_direct = render_pair(b, a, hrirs[az_b], hrirs[az_a])
    inverse_error = float(np.max(np.abs(inverse_direct - direct)))
    if inverse_error > 1e-12:
        raise ValueError(f"target reversal changed physical mixture: {inverse_error}")
    output.mkdir(parents=True)
    for name, data in (("source_A.wav", image_a), ("source_B.wav", image_b),
                       ("direct.wav", direct)):
        sf.write(output / name, data, SOFA_RATE, subtype="FLOAT")
    result = {"scene_id": scene_id, "inverse_scene_id": inverse_id,
              "geometry_id": geometry_id, "geometry_table": geometry_table,
              "inverse_geometry_id": row["target_swap_geometry_id"],
              "source_A_deg": az_a, "source_B_deg": az_b,
              "sample_rate_hz": SOFA_RATE, "samples_stereo": len(direct),
              "seconds_clean_speech": seconds,
              "peak_direct": float(np.max(np.abs(direct))),
              "inverse_max_abs_error_float64": inverse_error,
              "sofa_sha256": protocol["sofa_sha256"],
              "scene_manifest_sha256": protocol["scene_manifest_sha256"],
              "geometry_protocol_sha256": checksum(protocol_path),
              "source_A_sha256": scene["source_A"]["sha256"],
              "source_B_sha256": scene["source_B"]["sha256"],
              "receiver_indices_LR": spatial["receiver_indices_LR"],
              "note": "Stationary KEMAR ear signals, FLOAT WAV; no separator or controller gain."}
    (output / "render.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--protocol", type=Path, required=True)
    p.add_argument("--ears-root", type=Path, required=True)
    p.add_argument("--sofa", type=Path, required=True)
    p.add_argument("--scene-id", required=True)
    p.add_argument("--geometry-id", required=True)
    p.add_argument("--geometry-table", choices=("main", "all"), default="main")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    result = run(args.manifest, args.protocol, args.ears_root, args.sofa,
                 args.scene_id, args.geometry_id, args.output, args.geometry_table)
    print(json.dumps({"output": str(args.output), "scene_id": result["scene_id"],
                      "geometry_id": result["geometry_id"],
                      "inverse_max_abs_error_float64": result["inverse_max_abs_error_float64"]}),
          flush=True)


if __name__ == "__main__":
    main()
