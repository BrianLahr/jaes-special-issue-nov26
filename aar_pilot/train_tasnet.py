"""Train a MIMO TasNet variant (resumable, hard wall-clock cap).

diagnostic-008: NET-RAW, NET-SPATIAL (full size). diagnostic-010: NET-SMALL-RAW and
NET-SMALL-REF (small size; REF adds the look-direction blocking-matrix reference).

Loss: negative SNR on both ears between the delivered stream (decoder output delayed by
DELIVERY = 96 samples) and the clean, unshifted binaural target image delayed by exactly
DELIVERY samples; no lag search. Hyperparameters are frozen in
runs/diagnostic-008/PREREGISTRATION.md and runs/diagnostic-010/PREREGISTRATION.md; the only
difference between variants is --variant.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from aar_pilot.tasnet import DELIVERY, MULTI_NULL_DEG, VARIANTS, build_model, count_parameters, receptive_seconds, snr_loss  # noqa: E402
from aar_pilot.tasnet_data import SceneSampler, load_hrirs, speaker_split  # noqa: E402

SEED = 20261207
SMOKE = dict(n_basis=32, bottleneck=16, hidden=32, blocks=3, repeats=1)


class Scenes(torch.utils.data.Dataset):
    def __init__(self, sampler: SceneSampler, start: int, count: int):
        self.sampler, self.start, self.count = sampler, start, count

    def __len__(self):
        return self.count

    def __getitem__(self, i):
        mixture, target, _ = self.sampler.scene(self.start + i)
        return torch.from_numpy(mixture), torch.from_numpy(target)


def worker_init(_):
    torch.set_num_threads(1)


def checksum(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def look_direction_hrir(hrirs: dict, directions: tuple[float, ...] | None = None) -> torch.Tensor:
    """The measured 0 deg HRIR pair (h_L0, h_R0) used to render every training target, or the
    (M, 2, K) stack of measured pairs at ``directions`` (multi-null reference)."""
    if directions is None:
        if 0.0 not in hrirs:
            raise ValueError("no measured HRIR at 0 deg")
        return torch.from_numpy(np.stack(hrirs[0.0]).astype(np.float64))
    missing = [d for d in directions if d not in hrirs]
    if missing:
        raise ValueError(f"no measured HRIR at {missing}")
    return torch.from_numpy(np.stack([np.stack(hrirs[d]) for d in directions]).astype(np.float64))


def delivered_loss(model, mixture, target, deliver=None):
    """Delivered stream vs the clean target delayed by exactly the model's own delivery
    (96 samples for the 64/32 encoder, 24 for 16/8)."""
    d = model.delivery
    out = (deliver or model.deliver)(mixture)[..., d:]
    return snr_loss(out, target[..., :target.shape[-1] - d])


def save_atomic(obj, path: Path):
    tmp = path.with_suffix(".tmp")
    torch.save(obj, tmp)
    os.replace(tmp, path)


def train(args) -> None:
    torch.manual_seed(SEED)
    device = torch.device("cuda" if torch.cuda.is_available() and not args.cpu else "cpu")
    if device.type == "cuda":  # diagnostic-013 speed-ups: autotuned convolutions, TF32 matmuls
        torch.backends.cudnn.benchmark = True
        torch.backends.cuda.matmul.allow_tf32 = torch.backends.cudnn.allow_tf32 = True
    args.output.mkdir(parents=True, exist_ok=True)
    split = speaker_split(args.scenes_manifest, args.validation_run_manifest)
    hrirs = load_hrirs(args.sofa)
    # Look-direction jitter only in training; internal validation stays at exactly 0 deg so
    # that every variant's validation curve is measured on the same scenes.
    train_sampler = SceneSampler(args.ears, split["train"], hrirs, SEED,
                                 target_jitter_deg=args.target_jitter_deg, cache=args.ears_cache)
    val_sampler = SceneSampler(args.ears, split["internal_validation"], hrirs, SEED + 1, cache=args.ears_cache)
    null_dirs = MULTI_NULL_DEG if args.variant == "small-refmulti" else None
    reference = look_direction_hrir(hrirs, null_dirs) if VARIANTS[args.variant]["reference"] else None
    model = build_model(args.variant, SMOKE if args.smoke else None, reference,
                        win=args.win, stride=args.stride).to(device)
    model.grad_checkpoint = args.grad_checkpoint
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-5)
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, factor=0.5, patience=3)
    use_amp = device.type == "cuda" and not args.no_amp
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)
    state = dict(epoch=0, best=float("inf"), best_sig=float("inf"), bad=0, elapsed_s=0.0, nonfinite=0)
    last, best_path, log_path = args.output / "last.pt", args.output / "best.pt", args.output / "log.csv"
    config = dict(variant=args.variant, smoke=args.smoke, seed=SEED, batch=args.batch, lr=args.lr,
                  steps_per_epoch=args.steps_per_epoch, val_examples=args.val_examples,
                  max_hours=args.max_hours, amp=use_amp, delivery_samples=model.delivery,
                  win=model.win, stride=model.stride, early_stop=not args.no_early_stop, compile=args.compile, grad_checkpoint=args.grad_checkpoint,
                  target_jitter_deg=args.target_jitter_deg,
                  patience=args.patience, min_delta_db=args.min_delta_db,
                  target_azimuths_deg=train_sampler.target_choices,
                  size=SMOKE if args.smoke else VARIANTS[args.variant]["size"],
                  reference_taps=None if reference is None else int(reference.shape[-1]),
                  reference_directions_deg=None if reference is None else list(null_dirs or (0.0,)),
                  parameters=count_parameters(model), receptive_s=receptive_seconds(model),
                  split=split, n_train_files=len(train_sampler.files),
                  n_val_files=len(val_sampler.files), device=str(device),
                  gpu=torch.cuda.get_device_name(0) if device.type == "cuda" else None,
                  torch=torch.__version__)
    if last.exists():
        ckpt = torch.load(last, map_location=device, weights_only=False)
        if (ckpt["config"]["variant"] != args.variant or ckpt["config"]["smoke"] != args.smoke
                or ckpt["config"].get("target_jitter_deg", 0.0) != args.target_jitter_deg
                or ckpt["config"].get("win", 64) != model.win or ckpt["config"].get("stride", 32) != model.stride):
            raise ValueError("checkpoint belongs to another configuration")
        model.load_state_dict(ckpt["model"]); opt.load_state_dict(ckpt["opt"])
        sched.load_state_dict(ckpt["sched"]); scaler.load_state_dict(ckpt["scaler"])
        state = ckpt["state"]
        print(f"resumed at epoch {state['epoch']} after {state['elapsed_s']/3600:.2f} h", flush=True)
    (args.output / "config.json").write_text(json.dumps(config, indent=1), encoding="utf-8")
    started = time.perf_counter() - state["elapsed_s"]  # loader start-up counts against the budget
    loader_args = dict(batch_size=args.batch, num_workers=args.workers, worker_init_fn=worker_init,
                       pin_memory=device.type == "cuda", shuffle=False)
    if args.workers > 0:
        loader_args["prefetch_factor"] = 4
    # Internal validation: the same fixed scenes every epoch, rendered once and kept in memory
    # (spawning DataLoader workers on Windows costs ~45-60 s per loader).
    val_set = list(torch.utils.data.DataLoader(Scenes(val_sampler, 0, args.val_examples), **loader_args))
    # Training: ONE persistent loader over the whole remaining run. Epoch e still sees scenes
    # [e*steps*batch, (e+1)*steps*batch) of the deterministic sampler, exactly as before.
    epochs_left = (args.max_epochs - state["epoch"]) if args.max_epochs else 100_000
    first = state["epoch"] * args.steps_per_epoch * args.batch
    train_loader = torch.utils.data.DataLoader(
        Scenes(train_sampler, first, max(epochs_left, 1) * args.steps_per_epoch * args.batch),
        persistent_workers=args.workers > 0, **loader_args)
    batches = iter(train_loader)
    budget = args.max_hours * 3600 - args.margin_s if args.max_hours > 0 else float("inf")
    deliver = torch.compile(model.deliver) if args.compile else None  # same graph, fused kernels
    new_log = not log_path.exists()
    with log_path.open("a", newline="") as stream:
        log = csv.writer(stream)
        if new_log:
            log.writerow(["epoch", "train_loss", "val_loss", "lr", "elapsed_s", "step_s", "nonfinite"])
        stop = None
        while stop is None:
            epoch = state["epoch"]
            model.train()
            losses, t0 = [], time.perf_counter()
            for _ in range(args.steps_per_epoch):
                mixture, target = next(batches)
                if time.perf_counter() - started > budget:
                    stop = "time budget"
                    break
                mixture, target = mixture.to(device, non_blocking=True), target.to(device, non_blocking=True)
                with torch.autocast(device.type, dtype=torch.float16, enabled=use_amp):
                    loss = delivered_loss(model, mixture, target, deliver)
                if not torch.isfinite(loss):
                    state["nonfinite"] += 1
                    opt.zero_grad(set_to_none=True)
                    continue
                opt.zero_grad(set_to_none=True)
                scaler.scale(loss).backward()
                scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
                scaler.step(opt)
                scaler.update()
                losses.append(float(loss.detach()))
            if stop is not None and len(losses) < args.steps_per_epoch:
                break  # partial epoch: keep the last complete checkpoint
            step_s = (time.perf_counter() - t0) / max(len(losses), 1)
            model.eval()
            with torch.no_grad(), torch.autocast(device.type, dtype=torch.float16, enabled=use_amp):
                val = float(np.mean([float(delivered_loss(model, m.to(device), t.to(device)))
                                     for m, t in val_set]))
            sched.step(val)
            state["epoch"] = epoch + 1
            state["elapsed_s"] = time.perf_counter() - started
            # best.pt follows every improvement; the patience counter only resets on a
            # *substantial* one (>= min_delta_db below the last substantial best), so training
            # stops once `patience` epochs in a row add less than min_delta_db.
            improved = val < state["best"] - 1e-3
            if improved:
                state["best"] = val
            if val < state.get("best_sig", float("inf")) - args.min_delta_db:
                state["best_sig"], state["bad"] = val, 0
            else:
                state["bad"] += 1
            log.writerow([epoch + 1, float(np.mean(losses)), val, opt.param_groups[0]["lr"],
                          state["elapsed_s"], step_s, state["nonfinite"]])
            stream.flush()
            ckpt = dict(model=model.state_dict(), opt=opt.state_dict(), sched=sched.state_dict(),
                        scaler=scaler.state_dict(), state=state, config=config)
            if improved:
                save_atomic(dict(model=model.state_dict(), config=config, epoch=epoch + 1, val_loss=val),
                            best_path)
            save_atomic(ckpt, last)
            # every epoch's weights (diagnostic-013): the best model among epochs 1..E can be
            # chosen afterwards for any common epoch budget E
            save_atomic(dict(model=model.state_dict(), config=config, epoch=epoch + 1, val_loss=val),
                        args.output / f"epoch_{epoch + 1:03d}.pt")
            print(f"epoch {epoch+1} train {np.mean(losses):.3f} val {val:.3f} step {step_s:.3f}s "
                  f"elapsed {state['elapsed_s']/3600:.2f} h", flush=True)
            if state["bad"] >= args.patience and not args.no_early_stop:
                stop = "early stopping"
            elif args.max_epochs and state["epoch"] >= args.max_epochs:
                stop = "max epochs"
    del batches, train_loader  # shut the persistent workers down before writing the summary
    summary = dict(stop=stop, state=state, config=config,
                   best_sha256=checksum(best_path) if best_path.exists() else None)
    (args.output / "train_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(f"stopped: {stop}; best val {state['best']:.3f}", flush=True)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--variant", choices=tuple(VARIANTS), required=True)
    p.add_argument("--ears", type=Path, required=True)
    p.add_argument("--sofa", type=Path, required=True)
    p.add_argument("--scenes-manifest", type=Path, required=True)
    p.add_argument("--validation-run-manifest", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--max-hours", type=float, default=6.0)
    p.add_argument("--target-jitter-deg", type=float, default=0.0,
                   help="train with the target at a random measured azimuth within +-this (model still assumes 0)")
    p.add_argument("--margin-s", type=float, default=600.0, help="stop this early before the hard cap")
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--steps-per-epoch", type=int, default=1000)
    p.add_argument("--val-examples", type=int, default=256)
    p.add_argument("--patience", type=int, default=10)
    p.add_argument("--min-delta-db", type=float, default=1e-3,
                   help="validation must improve by at least this (dB) to reset the patience counter")
    p.add_argument("--max-epochs", type=int, default=0)
    p.add_argument("--no-early-stop", action="store_true", help="train exactly --max-epochs (fixed budget)")
    p.add_argument("--compile", action="store_true", help="torch.compile the training forward/backward")
    p.add_argument("--ears-cache", type=Path, default=None,
                   help="folder of EARS WAVs pre-decoded to .npy (same 48 kHz samples; tools/cache_ears.py)")
    p.add_argument("--grad-checkpoint", action="store_true",
                   help="activation checkpointing of the TCN blocks (less VRAM, same math, ~30%% slower)")
    p.add_argument("--win", type=int, default=64, help="encoder window L (samples)")
    p.add_argument("--stride", type=int, default=32, help="encoder hop S (samples)")
    p.add_argument("--workers", type=int, default=12)
    p.add_argument("--smoke", action="store_true", help="tiny model for pipeline tests only")
    p.add_argument("--cpu", action="store_true")
    p.add_argument("--no-amp", action="store_true")
    return p


if __name__ == "__main__":
    options = parser().parse_args()
    flag = "JAES_TASNET_TIMED_SUBPROCESS"
    if os.environ.get(flag) == "1":
        train(options)
    else:  # hard wall-clock cap for the whole variant, independent of the training loop
        try:
            subprocess.run([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]],
                           env=os.environ | {flag: "1"}, check=True,
                           timeout=options.max_hours * 3600 if options.max_hours > 0 else None)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            print(f"training job did not finish cleanly: {error}", file=sys.stderr, flush=True)
            sys.exit(1)
