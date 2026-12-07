"""Check the frozen EARS excerpts and level factors before spatial rendering.

Activity uses 20-ms frame energy relative to each excerpt's own 95th-percentile
frame energy. It is a diagnostic proxy for pauses, not a speech VAD or a filter.
This script never replaces, drops or reselects an input scene.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from jaes_oracle_pilot import SOFA_RATE, SPEECH_RATE, checksum, excerpt


def manifest_check(report: dict) -> None:
    expected = report.get("sha256_without_self_hash")
    copied = {k: v for k, v in report.items() if k != "sha256_without_self_hash"}
    actual = hashlib.sha256(json.dumps(copied, sort_keys=True,
                                    ensure_ascii=False).encode("utf-8")).hexdigest()
    if actual != expected:
        raise ValueError("scene manifest contents changed since generation")
    scenes = report.get("scenes", [])
    if len(scenes) != 54 or len({s["id"] for s in scenes}) != 54:
        raise ValueError("expected 54 distinct ordered scenes")
    if {s["split"] for s in scenes} != {"validation", "test"}:
        raise ValueError("unexpected scene splits")
    if report["summary"].get("manifest_schema") != "v2-equal-source-rms-invariant-to-target-swap":
        raise ValueError("quality check requires the v2 source-level manifest")


def activity_diagnostic(signal: np.ndarray, sample_rate: int = SOFA_RATE) -> dict:
    samples_per_frame = round(0.02 * sample_rate)
    count = len(signal) // samples_per_frame
    if count == 0 or not np.isfinite(signal).all():
        raise ValueError("empty or nonfinite signal")
    framed = signal[:count * samples_per_frame].reshape(count, samples_per_frame)
    frame_rms = np.sqrt(np.mean(np.square(framed, dtype=np.float64), axis=1))
    reference = float(np.percentile(frame_rms, 95))
    threshold = reference * 10 ** (-25 / 20)
    active = frame_rms >= threshold
    run = longest = 0
    for flag in active:
        run = 0 if flag else run + 1
        longest = max(longest, run)
    return {"frame_ms": 20, "activity_threshold_below_p95_db": 25,
            "fraction_active_frames": float(np.mean(active)),
            "longest_inactive_s": longest * 0.02,
            "peak": float(np.max(np.abs(signal))),
            "rms": float(np.sqrt(np.mean(np.square(signal, dtype=np.float64))))}


def inspect(report: dict, ears_root: Path) -> tuple[list[dict], dict]:
    manifest_check(report)
    root = ears_root.resolve(strict=True)
    if str(root).casefold() != str(report["summary"]["ears_root"]).casefold():
        raise ValueError("EARS root differs from the scene manifest")
    cache: dict[str, dict] = {}

    def load(source: dict) -> dict:
        relative = source["relative_path"]
        if relative not in cache:
            path = (root / relative).resolve(strict=True)
            if not path.is_relative_to(root):
                raise ValueError("source file is outside EARS root")
            if checksum(path) != source["sha256"]:
                raise ValueError(f"WAV changed since scene selection: {relative}")
            seconds = source["frames_48k"] / SPEECH_RATE
            audio = excerpt(path, seconds)
            diagnostics = activity_diagnostic(audio)
            if not np.isclose(diagnostics["rms"], source["rms_after_resampling"],
                              rtol=1e-10, atol=1e-12):
                raise ValueError(f"RMS changed since scene selection: {relative}")
            # The excerpt routine takes the central six seconds.
            import soundfile as sf
            actual_start = (sf.info(path).frames - source["frames_48k"]) // 2
            if actual_start != source["start_frame_48k"]:
                raise ValueError(f"excerpt offset changed: {relative}")
            cache[relative] = diagnostics
        return cache[relative]

    rows = []
    lookup = {scene["id"]: scene for scene in report["scenes"]}
    target_rms = float(report["summary"]["target_source_rms_after_resampling"])
    for scene in report["scenes"]:
        a, b = load(scene["source_A"]), load(scene["source_B"])
        ga, gb = (scene[f"source_{key}_scale_linear"] for key in ("A", "B"))
        if any(not np.isclose(level, target_rms, rtol=1e-10, atol=1e-12)
               for level in (ga * a["rms"], gb * b["rms"])):
            raise ValueError(f"source level changed: {scene['id']}")
        reverse_id = f"v2-{scene['split']}-{scene['speaker_B']}-{scene['speaker_A']}"
        other = lookup.get(reverse_id)
        if (other is None or scene["source_A"] != other["source_B"]
            or scene["source_B"] != other["source_A"]
            or not np.isclose(ga, other["source_B_scale_linear"])
            or not np.isclose(gb, other["source_A_scale_linear"])):
            raise ValueError(f"target reversal changes mixture: {scene['id']}")
        relative_scale_db = float(20 * np.log10(gb / ga))
        rows.append({"id": scene["id"], "split": scene["split"],
                     "speaker_A": scene["speaker_A"], "speaker_B": scene["speaker_B"],
                     "source_A": scene["source_A"]["relative_path"],
                     "source_B": scene["source_B"]["relative_path"],
                     "relative_B_to_A_scale_dB": relative_scale_db,
                     "A_active_fraction": a["fraction_active_frames"],
                     "B_active_fraction": b["fraction_active_frames"],
                     "A_longest_inactive_s": a["longest_inactive_s"],
                     "B_longest_inactive_s": b["longest_inactive_s"],
                     "A_peak_after_scale": a["peak"] * ga,
                     "B_peak_after_scale": b["peak"] * gb,
                     "flag_scale_over_6dB": abs(relative_scale_db) > 6,
                     "flag_activity_below_half": min(a["fraction_active_frames"],
                                                     b["fraction_active_frames"]) < 0.5,
                     "flag_inactive_over_1s": max(a["longest_inactive_s"],
                                                  b["longest_inactive_s"]) > 1.0,
                     "flag_source_peak_above_1": max(a["peak"] * ga,
                                                     b["peak"] * gb) > 1.0})
    # Reverse A/B scenes share the same physical excerpts: count them once.
    unique = [r for r in rows if r["speaker_A"] < r["speaker_B"]]
    summary = {"scenes": len(rows), "unique_speaker_pairs": len(unique),
               "unique_source_files": len(cache),
               "abs_scale_dB_quantiles_0_50_95_100": np.percentile(
                   [abs(r["relative_B_to_A_scale_dB"]) for r in unique],
                   [0, 50, 95, 100]).tolist(),
               "flags_by_unique_pair": {
                   key: sum(bool(r[key]) for r in unique)
                   for key in ("flag_scale_over_6dB", "flag_activity_below_half",
                               "flag_inactive_over_1s", "flag_source_peak_above_1")},
               "note": "Flags prompt inspection; they do not exclude or alter scenes."}
    return rows, summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--ears-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"output directory already exists: {args.output}")
    report = json.loads(args.manifest.read_text(encoding="utf-8"))
    rows, summary = inspect(report, args.ears_root)
    args.output.mkdir(parents=True)
    with (args.output / "quality.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
