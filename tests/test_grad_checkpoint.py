"""--grad-checkpoint must not change the training math: same losses and gradients over 3 steps."""
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aar_pilot.tasnet import build_model  # noqa: E402
from aar_pilot.train_tasnet import delivered_loss  # noqa: E402


def run(variant, win, stride, ckpt, steps=3):
    torch.manual_seed(0)
    model = build_model(variant, None, None, win=win, stride=stride).double()
    model.grad_checkpoint = ckpt
    model.train()
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-5)
    g = torch.Generator().manual_seed(1)
    losses, grads = [], []
    for _ in range(steps):
        x = torch.randn(2, 2, 4096, generator=g, dtype=torch.float64)
        t = torch.randn(2, 2, 4096, generator=g, dtype=torch.float64)
        opt.zero_grad(set_to_none=True)
        loss = delivered_loss(model, x, t)
        loss.backward()
        losses.append(loss.item())
        grads.append(torch.cat([p.grad.flatten() for p in model.parameters() if p.grad is not None]).clone())
        opt.step()
    return losses, grads


def check(variant, win, stride):
    l0, g0 = run(variant, win, stride, False)
    l1, g1 = run(variant, win, stride, True)
    dl = max(abs(a - b) for a, b in zip(l0, l1))
    dg = max((a - b).abs().max().item() / a.abs().max().item() for a, b in zip(g0, g1))
    print(f"{variant} {win}/{stride}: max|dloss|={dl:.2e} max rel|dgrad|={dg:.2e}")
    assert dl < 1e-10 and dg < 1e-10
    return dl, dg


def test_raw_l64():
    check("raw", 64, 32)


def test_small_raw_l16():
    check("small-raw", 16, 8)


if __name__ == "__main__":
    test_raw_l64(); test_small_raw_l16()
