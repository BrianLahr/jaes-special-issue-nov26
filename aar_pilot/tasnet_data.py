"""On-the-fly binaural training scenes for diagnostic-008 (no evaluation speaker can enter).

Target: an EARS utterance at azimuth 0 deg (look direction); interferer: another speaker at
a random measured KEMAR azimuth with |az| > EXCLUDE_DEG; relative level drawn from SIR_DB.
Both are rendered with the same MMHR-HRIR KEMAR set, distance and global delay origin as
the evaluation scenes (``horizontal_hrirs(sofa, 1.7)`` + ``binaural_image``), at 44.1 kHz.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import oaconvolve, resample_poly

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "provenance" / "rtx-20261203"))

SPEECH_RATE, FS = 48000, 44100
SEGMENT_S = 4.0
DRY_RMS = 0.02
SIR_DB = (-5.0, 5.0)
EXCLUDE_DEG = 10.0
N_INTERNAL_VAL = 8
SPEECH_PREFIXES = ("rainbow_", "sentences_", "freeform_speech_", "emo_")
SPEECH_EXCLUDE = ("_freeform.wav",)  # emo_*_freeform excluded: unscripted, long pauses


def speaker_split(scenes_manifest: Path, validation_run_manifest: Path | None = None) -> dict:
    """Training/internal-validation speakers from the 'train' split only.

    Raises if any validation-dyad speaker, validation-split speaker or test-split speaker
    would enter training. The internal validation holds out the last N_INTERNAL_VAL train
    speakers (lexical order), fixed before training.
    """
    manifest = json.loads(scenes_manifest.read_text(encoding="utf-8"))
    splits = {k: set(v) for k, v in manifest["summary"]["splits"].items()}
    train_pool = sorted(splits["train"])
    forbidden = splits["validation"] | splits["test"]
    dyads = set()
    if validation_run_manifest is not None:
        run = json.loads(validation_run_manifest.read_text(encoding="utf-8"))
        dyads = {c["scene"][f"speaker_{x}"] for c in run["cases"] for x in "AB"}
        forbidden |= dyads
    train, internal = train_pool[:-N_INTERNAL_VAL], train_pool[-N_INTERNAL_VAL:]
    if (set(train) | set(internal)) & forbidden or set(train) & set(internal):
        raise ValueError("speaker leakage into training")
    return dict(train=train, internal_validation=internal, forbidden=sorted(forbidden),
                validation_dyad_speakers=sorted(dyads))


def speech_files(ears: Path, speakers: list[str]) -> list[Path]:
    files = []
    for speaker in speakers:
        for path in sorted((ears / speaker).glob("*.wav")):
            if path.name.startswith(SPEECH_PREFIXES) and not path.name.endswith(SPEECH_EXCLUDE):
                files.append(path)
    if not files:
        raise ValueError("no speech files")
    return files


class SceneSampler:
    """Deterministic given (seed, index): the same index always yields the same scene."""

    def __init__(self, ears: Path, speakers: list[str], hrirs: dict, seed: int,
                 segment_s: float = SEGMENT_S, target_jitter_deg: float = 0.0, cache: Path | None = None):
        self.files = speech_files(ears, speakers)
        self.by_speaker = {}
        for path in self.files:
            self.by_speaker.setdefault(path.parent.name, []).append(path)
        self.speakers = sorted(self.by_speaker)
        if len(self.speakers) < 2:
            raise ValueError("need at least two speakers")
        self.hrirs = hrirs
        self.target_az = min(hrirs, key=lambda a: abs(a))
        if abs(self.target_az) > 1e-9:
            raise ValueError("no measured HRIR at 0 deg")
        self.interferer_az = sorted(a for a in hrirs if abs(a) > EXCLUDE_DEG)
        # Optional look-direction error (diagnostic-010 amendment): the target is rendered at a
        # measured azimuth drawn uniformly from |az| <= target_jitter_deg, while the model keeps
        # assuming 0 deg. The draw uses its own generator, so every other scene property
        # (speakers, excerpts, SIR, interferer azimuth) is identical with and without jitter.
        if not 0.0 <= target_jitter_deg < EXCLUDE_DEG:
            raise ValueError("target jitter must lie in [0, EXCLUDE_DEG)")
        self.target_choices = sorted(a for a in hrirs if abs(a) <= target_jitter_deg + 1e-9)
        self.seed = seed
        # diagnostic-013: optional .npy copies of the 48 kHz EARS files (identical samples, no WAV
        # decoding; memory-mapped). Resampling still runs on the same excerpt, so scenes are unchanged.
        self.cache = None if cache is None else Path(cache)
        self.ears_root = Path(ears)
        self.n = int(round(segment_s * FS)) // 32 * 32
        self.frames_in = int(np.ceil((self.n + 64) * SPEECH_RATE / FS))
        self.info = {}

    def _excerpt(self, rng, speaker: str) -> np.ndarray:
        for _ in range(8):
            path = self.by_speaker[speaker][rng.integers(len(self.by_speaker[speaker]))]
            cached = self._cached(path)
            frames = self.info.setdefault(path, len(cached) if cached is not None else sf.info(path).frames)
            if frames <= self.frames_in:
                continue
            start = int(rng.integers(frames - self.frames_in))
            if cached is not None:
                audio, rate = np.asarray(cached[start:start + self.frames_in], dtype=np.float64), SPEECH_RATE
            else:
                audio, rate = sf.read(path, start=start, frames=self.frames_in, dtype="float64")
            if rate != SPEECH_RATE or audio.ndim != 1:
                raise ValueError(f"unexpected EARS file {path}")
            audio = resample_poly(audio, 147, 160)[:self.n]
            rms = float(np.sqrt(np.mean(audio ** 2)))
            if rms > 1e-4:
                return audio / rms * DRY_RMS
        raise ValueError(f"no active excerpt for {speaker}")

    def _cached(self, path: Path):
        if self.cache is None:
            return None
        npy = self.cache / path.relative_to(self.ears_root).with_suffix(".npy")
        return np.load(npy, mmap_mode="r") if npy.exists() else None

    def scene(self, index: int) -> tuple[np.ndarray, np.ndarray, dict]:
        rng = np.random.default_rng([self.seed, index])
        sa, sb = rng.choice(len(self.speakers), size=2, replace=False)
        a = self._excerpt(rng, self.speakers[sa])
        b = self._excerpt(rng, self.speakers[sb])
        sir = float(rng.uniform(*SIR_DB))
        az = float(self.interferer_az[rng.integers(len(self.interferer_az))])
        b = b * 10 ** (-sir / 20)
        target_az = self.target_az
        if len(self.target_choices) > 1:
            jitter_rng = np.random.default_rng([self.seed, index, 1])
            target_az = float(self.target_choices[jitter_rng.integers(len(self.target_choices))])
        # overlap-add FFT convolution (diagnostic-013): same result as fftconvolve to ~1e-16
        # relative, cheaper for 307-tap HRIRs on 4 s signals
        image_a = np.stack([oaconvolve(a, h)[:self.n] for h in self.hrirs[target_az]])
        image_b = np.stack([oaconvolve(b, h)[:self.n] for h in self.hrirs[az]])
        meta = dict(target=self.speakers[sa], interferer=self.speakers[sb], azimuth_deg=az, sir_db=sir,
                    target_azimuth_deg=target_az)
        return (image_a + image_b).astype(np.float32), image_a.astype(np.float32), meta


def load_hrirs(sofa: Path) -> dict:
    from jaes_kemar_60deg_sweep import horizontal_hrirs

    hrirs, spatial = horizontal_hrirs(sofa, 1.7)
    if len(hrirs) != 180 or spatial["receiver_indices_LR"] != [0, 1]:
        raise ValueError("unexpected horizontal KEMAR geometry")
    return {float(k): [np.asarray(h, dtype=np.float64) for h in v] for k, v in hrirs.items()}

