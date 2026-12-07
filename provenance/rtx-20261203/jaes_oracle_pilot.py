"""One-scene EARS/MMHR-HRIR pilot for the shared JAES AAR signal model.

This is an oracle and data-path baseline, not a source-separator or GPU benchmark.
No source identity is inferred from audio: A and B are explicit speaker IDs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.signal import fftconvolve, resample_poly

SPEECH_RATE = 48_000
SOFA_RATE = 44_100
EXPECTED_KEMAR_MD5 = "6ebef4950764f0e6c4bde77a6fbd5fd4"


def checksum(path: Path, algorithm: str = "sha256") -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def attention_gain(yaw_deg: float, source_azimuth_deg: float,
                   sigma_deg: float, maximum_db: float) -> float:
    if sigma_deg <= 0 or maximum_db < 0:
        raise ValueError("sigma_deg must be positive; maximum_db nonnegative")
    delta = (source_azimuth_deg - yaw_deg + 180.0) % 360.0 - 180.0
    gain_db = maximum_db * np.exp(-0.5 * (delta / sigma_deg) ** 2)
    return float(10.0 ** (gain_db / 20.0))


def render_oracle(a: np.ndarray, b: np.ndarray,
                  gain_a: float, gain_b: float) -> tuple[np.ndarray, np.ndarray]:
    if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 2:
        raise ValueError("A and B must have identical (samples, 2) shapes")
    direct = a + b
    oracle = direct + (gain_a - 1.0) * a + (gain_b - 1.0) * b
    return direct, oracle


def tir_per_ear(a: np.ndarray, b: np.ndarray) -> list[float]:
    if a.shape != b.shape:
        raise ValueError("components must be aligned")
    pa = np.sum(np.square(a, dtype=np.float64), axis=0)
    pb = np.sum(np.square(b, dtype=np.float64), axis=0)
    if np.any(pa <= 0) or np.any(pb <= 0):
        raise ValueError("zero-energy component")
    return [float(v) for v in 10.0 * np.log10(pa / pb)]


def _attr_text(attribute: object) -> str:
    if isinstance(attribute, bytes):
        return attribute.decode("utf-8")
    return str(attribute)


def _delayed_hrir(h: np.ndarray, delay_samples: float) -> np.ndarray:
    if not np.isfinite(delay_samples) or delay_samples < 0:
        raise ValueError("invalid SOFA delay")
    locations = np.arange(len(h) + int(np.ceil(delay_samples)) + 2)
    return np.interp(locations - delay_samples, np.arange(len(h)), h,
                     left=0.0, right=0.0)


def load_hrirs(sofa: Path, azimuths: tuple[float, float],
               distance_m: float) -> tuple[list[list[np.ndarray]], dict]:
    import h5py  # Only needed for SOFA loading; pure signal checks stay lightweight.

    with h5py.File(sofa, "r") as f:
        source = f["SourcePosition"]
        if "spherical" not in _attr_text(source.attrs.get("Type", "")).lower():
            raise ValueError("SOFA SourcePosition must be spherical")
        if "degree" not in _attr_text(source.attrs.get("Units", "")).lower():
            raise ValueError("SOFA SourcePosition azimuth must use degrees")
        positions = np.asarray(source, dtype=np.float64)
        if positions.ndim != 2 or positions.shape[1] < 3:
            raise ValueError("SOFA positions must include azimuth/elevation/radius")
        receiver = f["ReceiverPosition"]
        if "cartesian" not in _attr_text(receiver.attrs.get("Type", "")).lower():
            raise ValueError("SOFA ReceiverPosition must be Cartesian")
        ears = np.squeeze(np.asarray(receiver, dtype=np.float64))
        if ears.shape != (2, 3):
            raise ValueError("expected two receivers with XYZ positions")
        left, right = int(np.argmax(ears[:, 1])), int(np.argmin(ears[:, 1]))
        if left == right or not (ears[left, 1] > 0 > ears[right, 1]):
            raise ValueError("cannot resolve left and right receivers")
        rates = np.asarray(f["Data.SamplingRate"]).ravel()
        if not np.allclose(rates, SOFA_RATE):
            raise ValueError("expected 44.1 kHz KEMAR SOFA")
        ir = f["Data.IR"]
        if ir.ndim != 3 or ir.shape[:2] != (len(positions), 2):
            raise ValueError("unexpected Data.IR dimensions")
        indices = []
        for azimuth in azimuths:
            errors = np.abs((positions[:, 0] - azimuth + 180) % 360 - 180)
            eligible = np.flatnonzero((errors < 1.01)
                                  & (np.abs(positions[:, 1]) < 1.01)
                                  & (np.abs(positions[:, 2] - distance_m) < 0.051))
            if len(eligible) != 1:
                raise ValueError(f"expected one HRIR at {azimuth} deg, 0 deg, "
                                 f"{distance_m} m; found {len(eligible)}")
            indices.append(int(eligible[0]))
        h = [[np.asarray(ir[i, ear, :], dtype=np.float64)
              for ear in (left, right)] for i in indices]
        delays = np.zeros((2, 2), dtype=np.float64)
        if "Data.Delay" in f:
            node = f["Data.Delay"]
            values = np.asarray(node, dtype=np.float64)
            if values.ndim != 2 or values.shape[1] != 2 or values.shape[0] not in (1, len(positions)):
                raise ValueError("unexpected SOFA Data.Delay dimensions")
            for j, i in enumerate(indices):
                delays[j] = values[0 if len(values) == 1 else i, [left, right]]
            units = _attr_text(node.attrs.get("Units", "samples")).lower()
            if "second" in units:
                delays *= SOFA_RATE
            elif "sample" not in units:
                raise ValueError(f"unrecognized Data.Delay unit: {units}")
            if not np.isfinite(delays).all():
                raise ValueError("nonfinite Data.Delay")
            delays -= delays.min()  # Only a common offset is irrelevant.
            h = [[_delayed_hrir(h[j][e], float(delays[j, e])) for e in range(2)]
                 for j in range(2)]
        metadata = {"source_positions": [positions[i, :3].tolist() for i in indices],
                    "receiver_indices_LR": [left, right],
                    "relative_delay_samples": delays.tolist(),
                    "hrir_lengths": [[len(ear) for ear in pair] for pair in h]}
    return h, metadata


def choose_speech(ears: Path, speaker: str, seconds: float) -> Path:
    import soundfile as sf

    if not speaker.startswith("p") or not speaker[1:].isdigit():
        raise ValueError("speaker must be an explicit EARS directory ID, e.g. p001")
    base = ears / speaker
    if not base.is_dir():
        raise FileNotFoundError(base)
    for candidate in sorted(base.glob("*.wav")):
        info = sf.info(candidate)
        if info.channels == 1 and info.samplerate == SPEECH_RATE and info.frames >= round(seconds * SPEECH_RATE):
            return candidate
    raise ValueError(f"no mono 48 kHz WAV at least {seconds} s in {base}")


def excerpt(path: Path, seconds: float) -> np.ndarray:
    import soundfile as sf

    frames = round(seconds * SPEECH_RATE)
    with sf.SoundFile(path) as stream:
        stream.seek((stream.frames - frames) // 2)
        audio = stream.read(frames, dtype="float64")
    if audio.shape != (frames,) or not np.isfinite(audio).all():
        raise ValueError(f"invalid speech excerpt: {path}")
    result = resample_poly(audio, 147, 160)
    if len(result) != round(seconds * SOFA_RATE):
        raise ValueError("resampling length mismatch")
    return result


def binaural_image(speech: np.ndarray, hrir: list[np.ndarray]) -> np.ndarray:
    ears = [fftconvolve(speech, h, mode="full") for h in hrir]
    length = max(map(len, ears))
    return np.stack([np.pad(x, (0, length - len(x))) for x in ears], axis=1)


def run(args: argparse.Namespace) -> dict:
    import soundfile as sf

    if args.speaker_a == args.speaker_b:
        raise ValueError("A and B must be different speaker IDs")
    if args.seconds <= 0 or args.distance_m <= 0:
        raise ValueError("seconds and distance must be positive")
    sofa = args.sofa.resolve(strict=True)
    if checksum(sofa, "md5") != EXPECTED_KEMAR_MD5:
        raise ValueError("KEMAR_s.sofa MD5 differs from frozen pilot; inspect the file before changing the protocol")
    speech_paths = [choose_speech(args.ears_root, s, args.seconds)
                    for s in (args.speaker_a, args.speaker_b)]
    hrir, spatial = load_hrirs(sofa, (args.azimuth_a, args.azimuth_b), args.distance_m)
    speech = [excerpt(p, args.seconds) for p in speech_paths]
    rms = [float(np.sqrt(np.mean(s * s))) for s in speech]
    if min(rms) <= 1e-5:
        raise ValueError("low-energy speech; do not silently replace the input")
    scale_b = rms[0] / rms[1]
    images = [binaural_image(s, h) for s, h in zip((speech[0], speech[1] * scale_b), hrir)]
    n = max(map(len, images))
    a, b = [np.pad(x, ((0, n - len(x)), (0, 0))) for x in images]
    ga = attention_gain(args.yaw_deg, args.azimuth_a, args.sigma_deg, args.maximum_db)
    gb = attention_gain(args.yaw_deg, args.azimuth_b, args.sigma_deg, args.maximum_db)
    direct, oracle = render_oracle(a, b, ga, gb)
    unity_direct, unity_oracle = render_oracle(a, b, 1.0, 1.0)
    if not np.array_equal(unity_direct, unity_oracle):
        raise AssertionError("unity gain changed the direct scene")
    if not np.allclose(oracle, ga * a + gb * b, rtol=1e-12, atol=1e-12):
        raise AssertionError("oracle source contributions do not add up")
    incoming = tir_per_ear(a, b)
    outgoing = tir_per_ear(ga * a, gb * b)
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"output already exists; use a new run directory: {output}")
    output.mkdir(parents=True)
    for name, data in (("source_A.wav", a), ("source_B.wav", b),
                       ("direct.wav", direct), ("oracle0.wav", oracle)):
        sf.write(output / name, data, SOFA_RATE, subtype="FLOAT")
    report = {"condition": "ORACLE0_vs_UNPROC_one_scene", "sample_rate_hz": SOFA_RATE,
              "samples": n, "seconds_speech": args.seconds,
              "speaker_A": args.speaker_a, "speaker_B": args.speaker_b,
              "input_A": str(speech_paths[0].resolve()), "input_B": str(speech_paths[1].resolve()),
              "input_A_sha256": checksum(speech_paths[0]), "input_B_sha256": checksum(speech_paths[1]),
              "sofa": str(sofa), "sofa_sha256": checksum(sofa), "hrir": spatial,
              "B_level_scale": scale_b, "azimuths_deg": [args.azimuth_a, args.azimuth_b],
              "yaw_deg": args.yaw_deg, "sigma_deg": args.sigma_deg,
              "maximum_gain_db": args.maximum_db, "gains_linear": [ga, gb],
              "unproc_TIR_A_over_B_dB_LR": incoming,
              "oracle0_TIR_A_over_B_dB_LR": outgoing,
              "oracle0_delta_TIR_dB_LR": [y - x for x, y in zip(incoming, outgoing)],
              "limitations": "Single deterministic scene and oracle only; no separator, GPU load, "
                             "listener benefit or statistical inference."}
    (output / "result.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "delta_TIR_dB_LR": report["oracle0_delta_TIR_dB_LR"]},
                     ensure_ascii=False), flush=True)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ears-root", type=Path, required=True)
    parser.add_argument("--sofa", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--speaker-a", default="p001")
    parser.add_argument("--speaker-b", default="p002")
    parser.add_argument("--azimuth-a", type=float, default=30.0)
    parser.add_argument("--azimuth-b", type=float, default=-30.0)
    parser.add_argument("--distance-m", type=float, default=1.7)
    parser.add_argument("--seconds", type=float, default=6.0)
    parser.add_argument("--yaw-deg", type=float, default=30.0)
    parser.add_argument("--sigma-deg", type=float, default=30.0)
    parser.add_argument("--maximum-db", type=float, default=10.0)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
