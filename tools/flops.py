"""Compute cost of the paper's networks: FLOP per second of audio (= FLOP/s needed in real time).

Counts with torch.utils.flop_counter (convolutions and matmuls, 2 FLOP per multiply-accumulate;
elementwise ops such as PReLU/LayerNorm/sigmoid are not counted, as usual in the literature).
The reference u (blocking FIR h_R*x_L - h_L*x_R) is counted too, since it runs on the device.
The cost is linear in length, so 1 s of input gives FLOP/s directly. Jitter does not change it.

  python tools/flops.py [--csv out.csv]
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import torch
from torch.utils.flop_counter import FlopCounterMode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aar_pilot.tasnet import FS, build_model, count_parameters, receptive_seconds  # noqa: E402

REF_TAPS = 307  # taps of the measured KEMAR look-direction HRIR pair (as in the trained -ref nets)
NETS = [  # paper name, variant, encoder window/hop
    ("NET-RAW", "raw", 64, 32),
    ("SMALL-RAW", "small-raw", 64, 32),
    ("SMALL-RAW-JIT4", "small-raw", 64, 32),
    ("SMALL-RAW-W16", "small-raw", 16, 8),
    ("SMALL-REF-W16", "small-ref", 16, 8),
    ("SMALL-REF-JIT4-W16", "small-ref", 16, 8),
]


def measure(variant: str, win: int, stride: int, ref_taps: int) -> dict:
    ref = torch.zeros(2, ref_taps) if variant.endswith("ref") else None
    model = build_model(variant, None, ref, win=win, stride=stride).eval()
    n = (FS // stride) * stride                    # 1 s, rounded to a whole number of hops
    x = torch.randn(1, 2, n)
    with torch.no_grad(), FlopCounterMode(display=False) as counter:
        model.deliver(x)
    flops = counter.get_total_flops() * FS / n     # per second of audio
    return dict(params=count_parameters(model), gflop_per_s=flops / 1e9,
                delivery_ms=1e3 * model.delivery / FS, receptive_s=receptive_seconds(model),
                frames_per_s=FS / stride)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", type=Path)
    p.add_argument("--ref-taps", type=int, default=REF_TAPS)
    args = p.parse_args()
    rows = []
    print(f"{'net':<20}{'params':>10}{'GFLOP/s':>10}{'latency ms':>12}{'receptive s':>13}")
    for name, variant, win, stride in NETS:
        r = dict(net=name, variant=variant, win=win, stride=stride, **measure(variant, win, stride, args.ref_taps))
        rows.append(r)
        print(f"{name:<20}{r['params']:>10,}{r['gflop_per_s']:>10.2f}{r['delivery_ms']:>12.2f}{r['receptive_s']:>13.2f}")
    if args.csv:
        with args.csv.open("w", newline="") as f:
            w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    main()
