"""diagnostic-013: speed-ups must not change the data or the model."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
import torch
from scipy.signal import fftconvolve, oaconvolve

from aar_pilot import tasnet_data
from aar_pilot.tasnet import build_model, delivery_samples

ROOT = Path(__file__).resolve().parents[1]


def test_oaconvolve_matches_fftconvolve():
    rng = np.random.default_rng(0)
    for _ in range(5):
        x = rng.standard_normal(176_384) * 0.02
        h = rng.standard_normal(307) * 0.1
        assert np.max(np.abs(oaconvolve(x, h) - fftconvolve(x, h))) <= 1e-10


def _fake_ears(root: Path, rng):
    for spk in ("p001", "p002", "p003"):
        (root / spk).mkdir(parents=True)
        for k in range(2):
            sf.write(root / spk / f"sentences_{k:02d}.wav", rng.uniform(-0.5, 0.5, 48000 * 6), 48000,
                     subtype="PCM_16")


def test_ears_cache_gives_identical_scenes(tmp_path):
    rng = np.random.default_rng(1)
    ears = tmp_path / "ears"
    _fake_ears(ears, rng)
    hrirs = {float(a): [rng.standard_normal(307) * 0.1, rng.standard_normal(307) * 0.1]
             for a in (0.0, 30.0, -30.0)}
    subprocess.run([sys.executable, str(ROOT / "tools" / "cache_ears.py"), "--ears", str(ears),
                    "--out", str(tmp_path / "npy")], check=True)
    plain = tasnet_data.SceneSampler(ears, ["p001", "p002", "p003"], hrirs, 7)
    cached = tasnet_data.SceneSampler(ears, ["p001", "p002", "p003"], hrirs, 7, cache=tmp_path / "npy")
    for i in range(6):
        ma, ta, meta_a = plain.scene(i)
        mb, tb, meta_b = cached.scene(i)
        assert meta_a == meta_b
        assert np.array_equal(ma, mb) and np.array_equal(ta, tb)


@pytest.mark.parametrize("win,stride,variant", [(64, 32, "small-raw"), (16, 8, "small-raw"), (16, 8, "small-ref")])
def test_causal_delivery(win, stride, variant):
    torch.manual_seed(0)
    ref = torch.randn(2, 307) * 0.1 if variant == "small-ref" else None
    model = build_model(variant, dict(n_basis=16, bottleneck=8, hidden=16, blocks=3, repeats=1), ref,
                        win=win, stride=stride).double().eval()
    assert model.delivery == delivery_samples(win, stride) == {64: 96, 16: 24}[win]
    x = torch.randn(1, 2, 4096, dtype=torch.float64)
    k = 2011
    y = x.clone()
    y[..., k:] = torch.randn_like(y[..., k:])
    with torch.no_grad():
        a, b = model.deliver(x), model.deliver(y)
    assert torch.equal(a[..., :k], b[..., :k])
    assert not torch.equal(a[..., k:k + model.delivery + 1], b[..., k:k + model.delivery + 1])
