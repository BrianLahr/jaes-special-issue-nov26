"""Scene pool for the statistical-robustness campaign (diagnostic-011).

The pilots used 3 disjoint validation dyads (18 scenes). This writes a frozen pool of
further disjoint dyads, in batches of three, so ``run.py --scene-pool ... --batch K``
builds 18-case runs that every downstream script reads unchanged:

* batch 1: the remaining disjoint validation dyads of the v2 manifest (p096-p097,
  p098-p099, p100-p101), copied verbatim from ``ears-scenes-v2``; never seen by any
  separator run and held out from network training, so the networks can be scored there too;
* batches 2..: new dyads of EARS *train-split* speakers p003-p089 (p001-p002 were the
  exploratory pilot), split label ``extra``. MASK, AuxIVA and the oracles learn nothing,
  so these speakers are exchangeable with the validation ones for them; the networks of
  diagnostics 008/010 trained on these speakers and must never be scored on ``extra``.

Excerpts follow the v2 protocol exactly: one eligible regular-read-speech file per speaker
(seeded choice), the central 6 s at 48 kHz (start = (frames - 288000) // 2), resampled to
44.1 kHz, scaled to RMS 0.02 (so A/B swap leaves the physical mixture unchanged).
The test split (p102-p107) is never opened.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "provenance" / "rtx-20261203"))

SOURCE_HASH = "973ba322d9b2888da127808e15c55077252d17449453d4670a5f3f73de6bb97d"
SEED = 20261208
SECONDS = 6.0
TARGET_RMS = 0.02
FRAMES_48K = 288000
VALIDATION_BATCH = ("v2-validation-p096-p097", "v2-validation-p098-p099", "v2-validation-p100-p101")
EXTRA_SPEAKERS = tuple(f"p{i:03d}" for i in range(3, 90))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def extra_dyads(speakers: tuple[str, ...], seed: int) -> list[tuple[str, str]]:
    """Seeded disjoint pairing; target A is the lexically smaller ID (A < B, as in v2)."""
    order = list(np.random.default_rng(seed).permutation(sorted(speakers)))
    return [tuple(sorted(order[i:i + 2])) for i in range(0, len(order) - 1, 2)]


def choose_file(eligible: list[dict], speaker: str, seed: int) -> dict:
    usable = sorted((e for e in eligible if e["frames"] > FRAMES_48K), key=lambda e: e["relative_path"])
    if not usable:
        raise ValueError(f"no eligible file of at least 6 s for {speaker}")
    rng = np.random.default_rng([seed, int(speaker[1:])])
    return usable[int(rng.integers(len(usable)))]


def source_entry(ears: Path, choice: dict, excerpt) -> tuple[dict, float]:
    path = (ears / choice["relative_path"]).resolve(strict=True)
    audio = excerpt(path, SECONDS)
    rms = float(np.sqrt(np.mean(np.square(audio, dtype=np.float64))))
    if not rms > 1e-4:
        raise ValueError(f"silent excerpt: {path}")
    entry = dict(relative_path=choice["relative_path"], sha256=sha256(path), stem=choice["stem"],
                 start_frame_48k=(choice["frames"] - FRAMES_48K) // 2, frames_48k=FRAMES_48K,
                 rms_after_resampling=rms, peak_after_resampling=float(np.max(np.abs(audio))))
    return entry, TARGET_RMS / rms


def build(args) -> dict:
    from jaes_oracle_pilot import excerpt

    if sha256(args.source_manifest) != SOURCE_HASH:
        raise ValueError("source manifest hash changed")
    source = json.loads(args.source_manifest.read_text(encoding="utf-8"))
    splits = {k: set(v) for k, v in source["summary"]["splits"].items()}
    if set(EXTRA_SPEAKERS) & (splits["validation"] | splits["test"]) or not set(EXTRA_SPEAKERS) <= splits["train"]:
        raise ValueError("extra speakers must come from the train split only")
    by_id = {s["id"]: s for s in source["scenes"]}
    first = [by_id[i] for i in VALIDATION_BATCH]
    if any(s["split"] != "validation" or s["speaker_A"] >= s["speaker_B"] for s in first):
        raise ValueError("unexpected validation batch")
    ears = args.ears.resolve(strict=True)
    cache, extra = {}, []
    for a, b in extra_dyads(EXTRA_SPEAKERS, args.seed):
        sources = {}
        for label, speaker in (("A", a), ("B", b)):
            if speaker not in cache:
                cache[speaker] = source_entry(
                    ears, choose_file(source["speakers"][speaker]["eligible"], speaker, args.seed), excerpt)
            sources[label] = cache[speaker]
        extra.append(dict(id=f"x-extra-{a}-{b}", split="extra", speaker_A=a, speaker_B=b,
                          source_A=sources["A"][0], source_B=sources["B"][0],
                          source_A_scale_linear=sources["A"][1], source_B_scale_linear=sources["B"][1]))
    batches = [dict(batch=1, pool="validation (held out from network training)", scenes=first)]
    for k in range(len(extra) // 3):
        batches.append(dict(batch=k + 2, pool="extra (EARS train-split speakers; no network scoring)",
                            scenes=extra[3 * k:3 * k + 3]))
    used = [s[f"speaker_{x}"] for batch in batches for s in batch["scenes"] for x in "AB"]
    if len(used) != len(set(used)) or set(used) & splits["test"]:
        raise ValueError("dyads must be disjoint and never use the test split")
    return dict(kind="aar scene pool (diagnostic-011)", created_utc=datetime.now(timezone.utc).isoformat(),
                source_manifest_sha256=SOURCE_HASH, seed=args.seed, seconds=SECONDS,
                target_source_rms_after_resampling=TARGET_RMS, ears_root=str(ears),
                definition=__doc__, unused_extra_dyads=[s["id"] for s in extra[3 * (len(extra) // 3):]],
                batches=batches)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source-manifest", type=Path, required=True)
    p.add_argument("--ears", type=Path, required=True)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--output", type=Path, required=True)
    options = p.parse_args()
    if options.output.exists():
        raise FileExistsError(options.output)
    pool = build(options)
    options.output.write_text(json.dumps(pool, indent=1), encoding="utf-8")
    print(f"pool: {len(pool['batches'])} batches; sha256={sha256(options.output)}")
