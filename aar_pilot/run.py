"""Freeze and run the bounded, validation-only EARS/KEMAR AAR pilot."""
from __future__ import annotations

import os

# Small CPU FFTs and linear systems; avoid oversubscription in the shared worker.
for variable in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[variable] = "1"

import argparse
import csv
import json
import shutil
import subprocess
import sys
import traceback
from importlib.metadata import version
from pathlib import Path
from time import perf_counter, time

import numpy as np
import soundfile as sf

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from aar_pilot import final_test, mbstoi_select
from aar_pilot.evaluation import contrasts, delayed, diagnostic_identity, reinforce
from aar_pilot.separator import (CALIBRATION_SECONDS, CONFIG, RECHECK_CONFIRM, KINDS, MARGIN_DB, Separation,
                                 infer_scene, make_config, sampled_hrir_templates,
                                 wrong_template_direction,
                                 scaled_parameters, with_compute_slot)
from jaes_kemar_60deg_sweep import horizontal_hrirs, matched_direction
from jaes_oracle_pilot import SOFA_RATE, checksum
from jaes_render_validation import checked_json, load_scaled, render_pair
from cec2_benchmark.jaes_sep.metrics import ild_ipd_errors

PARENT_SHA = "0cdbfaf305e0d9fc6721c77fc1a788580282ec35"
PINNED_SUBMODULE = "6bb203402e5c31f2d05fa5af57a40fbe706b98de"
SOURCE_HASH = "973ba322d9b2888da127808e15c55077252d17449453d4670a5f3f73de6bb97d"
PROTOCOL_HASH = "233f0155a84d7c5f04cb1f5a3589d6c658e905f466b9f6da3ab8c705437f4b84"
SOFA_HASH = "aa9cf9439e3450446ca18126e197b6d1fe8950cb504d1ed6a3e29be3c944a6cd"
# analytical_optimal_sigma_deg from the pinned parent, evaluated before scoring.
# Splits a run may open. "extra" = scene-pool dyads of EARS train-split speakers
# (diagnostic-011, separators and oracles only). The test split is never allowed.
ALLOWED_SPLITS = ("validation", "extra")
SIGMA = {20: 7.996405802586428, 60: 23.989217554312127, 120: 47.97843485695603}
MAX_GAIN_DB = 10.0


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, obj: dict) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(obj, stream, allow_nan=False, indent=2)
        stream.write("\n")


def revision(repo: Path) -> str:
    return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                   text=True, timeout=10).strip()


def verify_parent(parent: Path) -> None:
    if revision(parent) != PARENT_SHA:
        raise ValueError("wrong official benchmark revision")
    changes = subprocess.check_output(
        ["git", "--no-optional-locks", "-C", str(parent), "status", "--porcelain",
         "--untracked-files=all", "--", "src/aar_benchmark"], text=True, timeout=10)
    if changes:
        raise ValueError("official benchmark source is modified")
    sys.path.insert(0, str(parent / "src"))


def select_validation_dyads(scenes: list[dict], allowed_speakers: set[str], available,
                            split: str = "validation") -> list[dict]:
    used = set()
    selected = []
    for scene in sorted(scenes, key=lambda row: row["id"]):
        if scene["split"] != split:
            continue
        a, b = scene["speaker_A"], scene["speaker_B"]
        if a >= b or not {a, b} <= allowed_speakers or used.intersection((a, b)):
            continue
        if available(scene):
            selected.append(scene)
            used.update((a, b))
        if len(selected) == 3:
            return selected
    raise ValueError(f"could not select three available disjoint {split} dyads")


def frozen_inputs(args, spatial: dict) -> dict:
    from aar_benchmark.attention import gaussian_attention_gain

    protocol = checked_json(args.geometry, PROTOCOL_HASH)
    if checksum(args.source_manifest) != SOURCE_HASH or protocol["scene_manifest_sha256"] != SOURCE_HASH:
        raise ValueError("source manifest hash changed")
    source = read(args.source_manifest)
    summary = source["summary"]
    if summary["seconds"] != 6.0 or summary["target_source_rms_after_resampling"] != 0.02:
        raise ValueError("duration or source-level protocol changed")
    geometry_csv = args.geometry.parent / "all_measured_pairs.csv"
    if checksum(geometry_csv) != protocol["all_measured_pairs_sha256"]:
        raise ValueError("geometry table hash changed")
    with geometry_csv.open(newline="", encoding="utf-8") as stream:
        geometries = {int(float(row["source_B_deg"])): row["geometry_id"] for row in csv.DictReader(stream)
                      if float(row["source_A_deg"]) == 0.0 and abs(float(row["source_B_deg"])) in SIGMA}
    positions = {x["azimuth_deg"]: x["sofa_position_index"] for x in spatial["source_positions"]}
    ears_root = args.ears.resolve(strict=True)

    def available(scene: dict) -> bool:
        return all((ears_root / scene[f"source_{source}"]["relative_path"]).is_file()
                   for source in ("A", "B"))

    pool_info = {}
    gated = getattr(args, "final_test", None)
    if gated is not None:
        # diagnostic-013 final test: the three disjoint test dyads, opened once, behind the unlock.
        if args.scene_pool is not None:
            raise ValueError("the final test takes its dyads from the source manifest, not a scene pool")
        unlock = final_test.read_unlock(gated)
        if set(summary["splits"]["test"]) != set(final_test.TEST_SPEAKERS):
            raise ValueError("unexpected test speakers in the source manifest")
        selected = select_validation_dyads(source["scenes"], set(summary["splits"]["test"]), available, "test")
        pool_info = dict(final_test=unlock)
    elif args.scene_pool is not None:
        # diagnostic-011: one frozen batch of three disjoint dyads from the scene pool.
        if args.scene_pool_sha256 is None or checksum(args.scene_pool) != args.scene_pool_sha256:
            raise ValueError("scene pool hash missing or changed")
        pool = read(args.scene_pool)
        if pool["source_manifest_sha256"] != SOURCE_HASH:
            raise ValueError("scene pool built from another source manifest")
        batch = [b for b in pool["batches"] if b["batch"] == args.batch]
        if len(batch) != 1:
            raise ValueError(f"no batch {args.batch} in the scene pool")
        selected = batch[0]["scenes"]
        speakers = [s[f"speaker_{x}"] for s in selected for x in "AB"]
        if (len(selected) != 3 or len(set(speakers)) != 6 or not all(map(available, selected))
                or any(s["split"] not in ALLOWED_SPLITS for s in selected)
                or set(speakers) & set(summary["splits"]["test"])):
            raise ValueError("pool batch must hold three disjoint, available, non-test dyads")
        pool_info = dict(scene_pool=str(args.scene_pool.resolve()), scene_pool_sha256=args.scene_pool_sha256,
                         batch=args.batch, batch_pool=batch[0]["pool"])
    else:
        selected = select_validation_dyads(source["scenes"], set(summary["splits"]["validation"]), available)
    run_split = ("test" if gated is not None else
                 "validation" if all(s["split"] == "validation" for s in selected) else "extra")
    exposures = read(ROOT / "provenance" / "rtx-20261203" / "plan.json")
    cases = []
    for dyad_index, scene in enumerate(selected, 1):
        for separation, sigma in SIGMA.items():
            for side in (-1, 1):
                angle = side * separation
                directions = [matched_direction(x, positions) for x in (0.0, angle)]
                cases.append(dict(case_id=f"{scene['speaker_A']}-{scene['speaker_B']}_{angle:+04}",
                                  dyad_index=dyad_index, scene=scene, geometry_id=geometries[angle],
                                  separation_deg=separation, side=side, sigma_deg=sigma,
                                  yaw_deg=0.0, receiver_indices_LR=spatial["receiver_indices_LR"],
                                  gains=[gaussian_attention_gain(az, 0.0, sigma, MAX_GAIN_DB)[2]
                                         for az in directions],
                                  head_relative_sources=[dict(azimuth_deg=az, sofa_position_index=positions[az])
                                                         for az in directions]))
        for label in ("A", "B"):
            # Fail before scoring if a selected excerpt or its provenance is wrong.
            load_scaled(scene[f"source_{label}"], scene[f"source_{label}_scale_linear"],
                        ears_root, 6.0, 0.02)
    return dict(split=run_split, **pool_info, parent_sha=PARENT_SHA, parent_submodule=PINNED_SUBMODULE,
                revision=revision(ROOT), rate_hz=SOFA_RATE, n_fft=CONFIG.n_fft, hop=CONFIG.hop,
                scoring="Full rendered source A clock [0, scene_length), including startup and fallback",
                dataset="EARS regular read speech, KEMAR ears, anechoic static, 1.7 m, 0 deg elevation",
                seconds=6.0, dry_source_rms=0.02, source_manifest_sha256=SOURCE_HASH,
                geometry_protocol_sha256=PROTOCOL_HASH, geometry_table_sha256=checksum(geometry_csv),
                sofa_sha256=SOFA_HASH, mbstoi_gridcoarseness=1, **mbstoi_select.info(),
                environment={key: version(key) for key in ("numpy", "scipy", "soundfile", "h5py", "pyclarity")},
                python=sys.version,
                pilot_selection=("final test: lexical test IDs; A<B; greedy disjoint, available"
                                 if gated is not None else
                                 "scene pool batch (diagnostic-011)" if pool_info else
                                 "lexical validation IDs; A<B; greedy disjoint, available"),
                prior_exposed_scene_ids=[s["id"] for s in selected if s["id"] in exposures["scene_ids"]],
                previous_notebook_speaker_overlap=sorted(
                    {s[f"speaker_{label}"] for s in selected for label in ("A", "B")}
                    & {"p001", "p002", *(f"p{i:03d}" for i in range(98, 108))}),
                cases=cases)


def score(reference: np.ndarray, waveform: np.ndarray) -> float:
    from aar_benchmark.metrics import mbstoi_score

    if waveform.shape != reference.shape or not np.isfinite(waveform).all():
        raise ValueError("MBSTOI inputs must share the full finite binaural scoring interval")
    from aar_pilot import mbstoi_select

    impl = mbstoi_select.current()
    if impl in ("fast", "numba"):
        from aar_pilot.fast_mbstoi import mbstoi_fast

        value = mbstoi_fast(reference[:, 0], reference[:, 1], waveform[:, 0], waveform[:, 1],
                            SOFA_RATE, 1, engine="numba" if impl == "numba" else "numpy")
    else:
        value = mbstoi_score(reference[:, 0], reference[:, 1], waveform[:, 0], waveform[:, 1],
                             SOFA_RATE, 1)
    if not np.isfinite(value):
        raise ValueError("nonfinite MBSTOI")
    return value


def save_audio(path: Path, audio: np.ndarray) -> str:
    sf.write(path, audio, SOFA_RATE, subtype="DOUBLE")
    return checksum(path)


def checked_audio(path: Path, digest: str) -> np.ndarray:
    if checksum(path) != digest:
        raise ValueError(f"archived WAV changed: {path}")
    waveform, rate = sf.read(path, always_2d=True, dtype="float64")
    if rate != SOFA_RATE or waveform.shape[1] != 2 or not np.isfinite(waveform).all():
        raise ValueError(f"archived WAV is not a finite 44.1 kHz stereo signal: {path}")
    return waveform


def copy_verified(source: Path, destination: Path, digest: str) -> str:
    """Reuse an archived WAV byte for byte; re-encoding changes header bytes only."""
    if checksum(source) != digest:
        raise ValueError(f"archived WAV changed: {source}")
    shutil.copyfile(source, destination)
    if checksum(destination) != digest:
        raise ValueError(f"copied WAV changed: {destination}")
    return digest


def recover_case(cache: Path, case: dict) -> tuple:
    case_id = case["case_id"]
    prior = read(cache / "records" / f"{case_id}.json")
    if prior["status"] != "valid" or prior["geometry_id"] != case["geometry_id"]:
        raise ValueError(f"missing valid earlier capture for {case_id}")
    origin = cache / "scenes" / case_id
    a, b = (checked_audio(origin / f"source_{label}.wav", prior["references_sha256"][f"source_{label}"])
            for label in ("A", "B"))
    direct = checked_audio(origin/"mixture.wav", prior["input_sha256"])
    estimates = {}
    for method, metrics in prior["methods"].items():
        sub = origin / method
        streams = np.stack([checked_audio(sub/name, metrics["source_images_sha256"][name])
                            for name in ("estimate_A.wav", "estimate_B.wav")], axis=1)
        timing = read(sub / "timeline.json")
        if (len(streams) != len(direct) or metrics["delay_samples"] != CONFIG.n_fft
                or metrics["input_sha256"]["mixture"] != prior["input_sha256"]):
            raise ValueError("cached streams do not match the original schedule or mixture")
        estimates[method] = Separation(streams, timing["blocks"], metrics["first_available_sample"],
            metrics["identity"], np.array(timing["block_ms"]), metrics["rejected_updates"], CONFIG.n_fft)
    if not np.array_equal(a+b, direct) or set(estimates) != set(KINDS):
        raise ValueError("cached renders do not reconstruct paired direct scene")
    return a, b, direct, estimates, prior


def secondary(estimate, a, b, mixture, identity_available_samples: int, guard_start: int):
    from aar_benchmark.metrics import separator_metrics, si_sdr

    delay = estimate.delay_samples
    output_start = max(guard_start, delay)
    if not identity_available_samples or len(a) - output_start < CONFIG.n_fft:
        return None
    aligned = estimate.objects[output_start:]
    ref = slice(output_start - delay, len(a) - delay)
    target, other = a[ref], b[ref]
    result = separator_metrics(aligned[:, 0], aligned[:, 1], target, other)
    result.update(diagnostic_identity(aligned, target, other, si_sdr, SOFA_RATE))
    for ear, label in enumerate(("L", "R")):
        value = si_sdr(target[:, ear], aligned[:, 0, ear])
        result[f"si_sdr_{label}_db"] = value
        result[f"delta_si_sdr_{label}_db"] = value - si_sdr(target[:, ear], mixture[ref, ear])
    result.update(ild_ipd_errors(target, aligned[:, 0], SOFA_RATE))
    result.update(source_interval_samples=[ref.start, ref.stop], itd=None, iacc=None)
    return result


def run_case(args, frozen: dict, case: dict, hrirs: dict, spatial: dict, legacy: bool) -> dict:
    then = perf_counter()
    scene = case["scene"]
    if scene["split"] not in final_test.allowed_splits(ALLOWED_SPLITS, frozen):
        raise ValueError("test or unknown split blocked before opening audio")
    out = args.output / "scenes" / case["case_id"]
    out.mkdir(parents=True, exist_ok=False)
    prior = None
    if args.cache is not None:
        a, b, direct, estimates, prior = recover_case(args.cache, case)
    else:
        speech = [load_scaled(scene[f"source_{label}"], scene[f"source_{label}_scale_linear"],
                              args.ears.resolve(), frozen["seconds"], frozen["dry_source_rms"])
                  for label in ("A", "B")]
        directions = [row["azimuth_deg"] for row in case["head_relative_sources"]]
        a, b, direct = render_pair(*speech, *(hrirs[az] for az in directions))
    cached = None if prior is None else args.cache / "scenes" / case["case_id"]
    input_hash = (save_audio(out / "mixture.wav", direct) if cached is None else
                  copy_verified(cached / "mixture.wav", out / "mixture.wav", prior["input_sha256"]))
    write(out / "scene.json", case | dict(mixture_sha256=input_hash))
    if prior is None:
        estimates = {method: infer_scene(out, case, hrirs, spatial, method, CONFIG,
                                         calibration_seconds=args.calibration_seconds,
                                         recheck_seconds=args.identity_recheck_seconds,
                                         template_offset_deg=args.template_offset_deg)
                     for method in KINDS}
    estimates = {name: with_compute_slot(result, CONFIG, drop_late=args.deadline_policy == "drop")
                 for name, result in estimates.items()}
    directions = [row["azimuth_deg"] for row in case["head_relative_sources"]]
    _, template_policy = sampled_hrir_templates(*(hrirs[az] for az in directions), CONFIG.n_fft)
    mask_parameters, iva_parameters = scaled_parameters(CONFIG)
    references = ({f"source_{label}": save_audio(out / f"source_{label}.wav", source)
                   for label, source in (("A", a), ("B", b))} if cached is None else
                  {f"source_{label}": copy_verified(cached / f"source_{label}.wav",
                                                    out / f"source_{label}.wav",
                                                    prior["references_sha256"][f"source_{label}"])
                   for label in ("A", "B")})
    d = {method: est.delay_samples for method, est in estimates.items()}
    if any(value != CONFIG.delay_samples + CONFIG.hop + CONFIG.hop for value in d.values()):
        raise ValueError("delivery delay does not match declared schedule")
    if prior is not None and any(d[method] != prior["methods"][method]["delay_samples"] + CONFIG.hop
                                 for method in d):
        raise ValueError("retimed delivery did not add exactly one compute hop")
    gains = tuple(case["gains"])
    clean = np.stack((a, b), axis=1)
    oracle0 = reinforce(direct, clean, gains)
    if cached is None:
        oracle0_hash = save_audio(out / "ORACLE0.wav", oracle0)
        scores = dict(UNPROC=score(a, direct), ORACLE0=score(a, oracle0))
    else:
        prior_oracle = checked_audio(cached / "ORACLE0.wav", prior["audio_sha256"]["ORACLE0"])
        if not np.array_equal(oracle0, prior_oracle):
            raise ValueError("zero-delay conditions changed; cannot reuse MBSTOI")
        oracle0_hash = copy_verified(cached / "ORACLE0.wav", out / "ORACLE0.wav",
                                     prior["audio_sha256"]["ORACLE0"])
        scores = {name: prior["scores"][name] for name in ("UNPROC", "ORACLE0")}
    audio_hashes = dict(UNPROC=input_hash, ORACLE0=oracle0_hash)
    for delay in sorted(set(d.values())):
        name = f"ORACLE_D_{delay}"
        y = reinforce(direct, delayed(clean, delay), gains)
        scores[name] = score(a, y)
        audio_hashes[name] = save_audio(out / f"{name}.wav", y)
    records = {}
    common_start = max(est.first_available_sample or len(a) for est in estimates.values())
    for method, est in estimates.items():
        sub = out / method
        sub.mkdir()
        files = {f"estimate_{label}.wav": save_audio(sub / f"estimate_{label}.wav", est.objects[:, i])
                 for i, label in enumerate(("A", "B"))}
        y = reinforce(direct, est.objects, gains)
        # Score exactly the waveform materialized to a lossless float64 WAV.
        audio_hashes[method] = save_audio(sub / "output.wav", y)
        actual, rate = sf.read(sub / "output.wav", always_2d=True, dtype="float64")
        if rate != SOFA_RATE or not np.array_equal(actual, y):
            raise ValueError("materialized output differs from AAR waveform")
        scores[method] = scores["UNPROC"] if np.array_equal(actual, direct) else score(a, actual)
        deadline_ms = 1e3 * CONFIG.hop / SOFA_RATE
        active_n = sum(block["emission_stop_exclusive"] - block["emission_start"]
                       for block in est.trace if block["used_for_reinforcement"])
        diagnostic = secondary(est, a, b, direct, active_n, est.first_available_sample or len(a))
        matched_si = secondary(est, a, b, direct, active_n, common_start)
        write(sub / "timeline.json", dict(blocks=est.trace, block_ms=est.block_ms.tolist()))
        record = dict(
            method=method, output_kind=KINDS[method], model_revision=frozen["revision"],
            inference_revision=(frozen["revision"] if prior is None else prior["methods"][method]["model_revision"]),
            input_sha256=dict(mixture=input_hash, sofa=SOFA_HASH,
                              ears_A=scene["source_A"]["sha256"], ears_B=scene["source_B"]["sha256"]),
            source_images_sha256=files, output_sha256=audio_hashes[method],
            sample_rate_hz=SOFA_RATE, n_fft=CONFIG.n_fft, hop=CONFIG.hop,
            delay_samples=d[method], delay_ms=1e3*d[method]/SOFA_RATE,
            wola_array_shift_samples=CONFIG.delay_samples, block_collection_samples=CONFIG.hop,
            reserved_compute_samples=CONFIG.hop,
            delivery="compute after block collection; play at next hop on the direct clock",
            auxiliary_input=("same-scene measured head-relative HRIRs for masking" if method == "MASK"
                             else "mixture for continued demixing; same-scene HRIRs label the components"),
            configuration=(mask_parameters | dict(unreliable_relative_magnitude=0.005) if method=="MASK"
                           else iva_parameters | dict(identity_margin_db=MARGIN_DB)),
            template_policy=template_policy, deadline_policy=args.deadline_policy,
            template_offset_deg=args.template_offset_deg,
            template_A_azimuth_deg=wrong_template_direction(*directions, args.template_offset_deg, hrirs),
            initialization=("fixed template order, first nonnegative nominal WOLA block" if method == "MASK"
                            else f"single decision after {args.calibration_seconds}s rounded up to a hop; "
                                 + ("no retry, fixed labels thereafter; continued filter updates"
                                    if args.identity_recheck_seconds is None else
                                    f"causal template re-check every {args.identity_recheck_seconds}s "
                                    f"(rounded up to a hop), labels swap after {RECHECK_CONFIRM} consecutive "
                                    "confident disagreements; continued filter updates")),
            identity=est.identity_decision, first_available_sample=est.first_available_sample,
            identity_available=est.first_available_sample is not None,
            first_available_ms=(None if est.first_available_sample is None
                                else 1e3 * est.first_available_sample / SOFA_RATE),
            fallback_fraction=1-active_n/len(a), rejected_updates=est.rejected_updates,
            active_deadline_fallback_blocks=sum(block["deadline_fallback"] for block in est.trace),
            kept_overrun_blocks=sum(block.get("deadline_overrun_kept", False) for block in est.trace),
            block_ms=dict(zip(("p50", "p95", "p99", "max"), np.percentile(est.block_ms, [50,95,99,100]).tolist())),
            hop_deadline_ms=deadline_ms, block_count=len(est.block_ms),
            overruns=int(np.count_nonzero(est.block_ms > deadline_ms)),
            secondary=diagnostic, matched_secondary=matched_si)
        write(sub / "result.json", record)
        records[method] = record | contrasts(scores[method], scores["UNPROC"], scores["ORACLE0"],
                                            scores[f"ORACLE_D_{d[method]}"])
    legacy_scores = None
    if legacy:
        if len(set(d.values())) != 1:
            raise ValueError("legacy common-delay diagnostic requires equal delays")
        shift = next(iter(d.values()))
        reference = delayed(a, shift)
        base = delayed(direct, shift)
        legacy_scores = dict(UNPROC=score(reference, base),
                             ORACLE0_ALIGNED=score(reference, reinforce(base, delayed(clean, shift), gains)))
        legacy_scores.update({m: score(reference, reinforce(base, e.objects, gains))
                              for m, e in estimates.items()})
    return dict(case_id=case["case_id"], dyad_index=case["dyad_index"], geometry_id=case["geometry_id"],
                separation_deg=case["separation_deg"], side=case["side"], status="valid",
                scores=scores, methods=records, input_sha256=input_hash, references_sha256=references,
                audio_sha256=audio_hashes, score_interval_samples=[0, len(a)],
                legacy_aligned_diagnostic=legacy_scores, elapsed_s=perf_counter()-then)


def cli(args) -> None:
    global CONFIG
    launched = perf_counter()
    CONFIG = make_config(args.n_fft)
    if CONFIG.n_fft != 512 and (args.cache is not None or args.stage == "retime"):
        raise ValueError("cached separations are 512/256; other FFT sizes must run from scratch")
    if ((args.identity_recheck_seconds is not None or args.calibration_seconds != CALIBRATION_SECONDS
            or args.template_offset_deg != 0)
            and (args.cache is not None or args.stage == "retime")):
        raise ValueError("identity safeguard, calibration and template changes require fresh inference")
    verify_parent(args.parent)
    if checksum(args.sofa) != SOFA_HASH:
        raise ValueError("unexpected KEMAR SOFA hash")
    hrirs, spatial = horizontal_hrirs(args.sofa, 1.7)
    if len(hrirs) != 180 or spatial["receiver_indices_LR"] != [0, 1]:
        raise ValueError("unexpected horizontal KEMAR geometry")
    manifest_path = args.output / "manifest.json"
    if args.stage == "retime":
        if args.cache is None:
            raise ValueError("retime requires the earlier frozen run directory")
        original = args.cache / "manifest.json"
        if checksum(original) != args.manifest_sha256:
            raise ValueError("earlier manifest hash does not match")
        frozen = read(original)
        args.output.mkdir(exist_ok=False)
        (args.output / "records").mkdir()
        frozen.update(revision=revision(ROOT), input_manifest_sha256=args.manifest_sha256,
                      schedule="reserve one complete hop after collection for compute")
        write(manifest_path, frozen)
    elif args.stage in ("cell", "freeze"):
        args.output.mkdir(exist_ok=False)
        (args.output / "records").mkdir()
        frozen = frozen_inputs(args, spatial)
        if args.deadline_policy != "drop":
            frozen["deadline_policy"] = args.deadline_policy
        if args.identity_recheck_seconds is not None:
            frozen["identity_recheck_seconds"] = args.identity_recheck_seconds
        if args.calibration_seconds != CALIBRATION_SECONDS:
            frozen["calibration_seconds"] = args.calibration_seconds
        if args.template_offset_deg != 0:
            frozen["template_offset_deg"] = args.template_offset_deg
        write(manifest_path, frozen)
    else:
        frozen = read(manifest_path)
        if frozen["revision"] != revision(ROOT) or checksum(manifest_path) != args.manifest_sha256:
            raise ValueError("unmatched code revision or frozen manifest")
        if (frozen["n_fft"], frozen["hop"]) != (CONFIG.n_fft, CONFIG.hop):
            raise ValueError("--n-fft differs from the frozen manifest")
        if frozen.get("deadline_policy", "drop") != args.deadline_policy:
            raise ValueError("--deadline-policy differs from the frozen manifest")
        if frozen.get("identity_recheck_seconds") != args.identity_recheck_seconds:
            raise ValueError("--identity-recheck-seconds differs from the frozen manifest")
        if frozen.get("calibration_seconds", CALIBRATION_SECONDS) != args.calibration_seconds:
            raise ValueError("--calibration-seconds differs from the frozen manifest")
        if frozen.get("template_offset_deg", 0.0) != args.template_offset_deg:
            raise ValueError("--template-offset-deg differs from the frozen manifest")
    cases = frozen["cases"]
    final_test.check_manifest(frozen, getattr(args, "final_test", None))
    allowed = final_test.allowed_splits(ALLOWED_SPLITS, frozen)
    if (frozen["split"] not in allowed or len(cases) != 18 or
            any(row["scene"]["split"] not in allowed for row in cases)
            or (frozen["split"] == "validation" and any(row["scene"]["split"] != "validation" for row in cases))):
        raise ValueError("expected an exact 18-case validation, extra or gated test manifest")
    if args.stage == "freeze":
        block = []  # manifest only: the grid job is submitted with its hash
    else:
        block = cases[:1] if args.stage == "cell" else [row for row in cases if row["dyad_index"] <= args.dyads]
    for case in block:
        file = args.output / "records" / f"{case['case_id']}.json"
        if file.exists():
            if read(file)["status"] != "valid":
                raise ValueError(f"previous failure is preserved; controlled rerun required: {file}")
            continue
        then = perf_counter()
        try:
            result = run_case(args, frozen, case, hrirs, spatial,
                              legacy=case is cases[0] and args.stage in ("cell", "retime"))
        except Exception as error:
            traceback.print_exc()
            write(file, dict(status="technical_failure", case_id=case["case_id"],
                             error=str(error), elapsed_s=perf_counter()-then))
            raise
        write(file, result)
        # Timing-only line: size the campaign before viewing the initial scores.
        print(f"{case['case_id']} valid; elapsed_s={result['elapsed_s']:.3f}", flush=True)
    print(f"manifest_sha256={checksum(manifest_path)} elapsed_total_s={perf_counter()-launched:.3f}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--ears", type=Path, required=True)
    parser.add_argument("--sofa", type=Path, required=True)
    parser.add_argument("--source-manifest", type=Path, required=True)
    parser.add_argument("--geometry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--stage", choices=("cell", "grid", "retime", "freeze"), required=True)
    parser.add_argument("--scene-pool", type=Path, help="diagnostic-011 scene pool (scene_pool.py)")
    parser.add_argument("--scene-pool-sha256")
    parser.add_argument("--batch", type=int, help="batch of the scene pool (three dyads)")
    parser.add_argument("--final-test", type=Path,
                        help="diagnostic-013 final-test unlock (aar_pilot/final_test.py); opens p102-p107 once")
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--dyads", choices=(1, 2, 3), type=int, default=3)
    parser.add_argument("--timeout", type=int, required=True, help="hard budget in seconds for this job")
    parser.add_argument("--n-fft", type=int, choices=(512, 256, 128, 64), default=512,
                        help="50%% overlap; 512 reproduces validation-002 exactly")
    parser.add_argument("--deadline-policy", choices=("drop", "keep"), default="drop",
                        help="drop: late blocks fall back to direct (frozen contract); "
                             "keep: late blocks are kept and counted (algorithmic diagnostic)")
    parser.add_argument("--identity-recheck-seconds", type=float, default=None,
                        help="AuxIVA identity safeguard: causal template re-check interval "
                             "(default off, which reproduces the frozen pilots)")
    parser.add_argument("--calibration-seconds", type=float, default=CALIBRATION_SECONDS,
                        help="AuxIVA calibration before the first identity decision")
    parser.add_argument("--template-offset-deg", type=float, default=0.0,
                        help="diagnostic-009: template of A taken this many degrees towards B "
                             "(wrong look direction); 0 reproduces the frozen pilots")
    mbstoi_select.add_argument(parser)
    options = parser.parse_args()
    mbstoi_select.select(options.mbstoi)
    worker_flag = "JAES_AAR_PILOT_TIMED_SUBPROCESS"
    if os.environ.get(worker_flag) == "1":
        cli(options)
    else:
        try:
            subprocess.run([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]],
                           env=os.environ | {worker_flag: "1"}, check=True, timeout=options.timeout)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            print(f"Pilot job did not finish: {error}", file=sys.stderr, flush=True)
            sys.exit(1)
