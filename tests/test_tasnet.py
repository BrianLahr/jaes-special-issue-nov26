"""diagnostic-008: causality, delivery delay and shapes of the MIMO TasNet."""
import json
from pathlib import Path

import numpy as np
import pytest
import torch

from aar_pilot import tasnet
from aar_pilot.tasnet import DELIVERY, STRIDE, WIN, MIMOTasNet, count_parameters, receptive_seconds, snr_loss

ROOT = Path(__file__).resolve().parents[1]
SMALL = dict(n_basis=16, bottleneck=8, hidden=16, blocks=3, repeats=2)


@pytest.mark.parametrize("spatial", [False, True])
def test_shapes(spatial):
    torch.manual_seed(0)
    model = MIMOTasNet(spatial, **SMALL)
    x = torch.randn(3, 2, STRIDE * 50)
    assert model(x).shape == x.shape and model.deliver(x).shape == x.shape
    with pytest.raises(ValueError):
        model(torch.randn(1, 2, STRIDE * 50 + 1))


@pytest.mark.parametrize("spatial", [False, True])
@pytest.mark.parametrize("phase", [0, 1, STRIDE - 1])
def test_delivered_stream_ignores_future_samples(spatial, phase):
    torch.manual_seed(1)
    model = MIMOTasNet(spatial, **SMALL).eval()
    x = torch.randn(1, 2, STRIDE * 120, dtype=torch.float64)
    model = model.double()
    k = STRIDE * 60 + phase
    y = x.clone()
    y[..., k:] += torch.randn_like(y[..., k:])
    with torch.no_grad():
        a, b = model.deliver(x), model.deliver(y)
    np.testing.assert_array_equal(a[..., :k].numpy(), b[..., :k].numpy())
    # the change does reach the output after the delivery delay
    assert not torch.equal(a[..., k + DELIVERY:], b[..., k + DELIVERY:])


def test_decoder_lookahead_is_bounded_by_the_window():
    """The undelayed decoder output may look at most WIN-1 samples ahead; DELIVERY covers it."""
    torch.manual_seed(2)
    model = MIMOTasNet(False, **SMALL).double().eval()
    x = torch.randn(1, 2, STRIDE * 80, dtype=torch.float64)
    worst = 0
    for phase in range(STRIDE):
        k = STRIDE * 40 + phase
        y = x.clone()
        y[..., k] += 1.0
        with torch.no_grad():
            diff = (model(x) - model(y)).abs().sum(dim=(0, 1))
        first = int(torch.nonzero(diff > 0)[0])
        worst = max(worst, k - first)
    assert worst <= WIN - 1 < DELIVERY


def test_delivery_shift_of_an_identity_network_is_96(monkeypatch):
    model = MIMOTasNet(False, **SMALL)
    monkeypatch.setattr(model, "forward", lambda x: x)
    x = torch.zeros(1, 2, STRIDE * 20)
    x[..., 100] = 1.0
    peak = int(torch.argmax(model.deliver(x)[0, 0]))
    assert peak - 100 == DELIVERY == 96


def test_full_size_models_match_the_preregistered_budget():
    raw, spatial = MIMOTasNet(False), MIMOTasNet(True)
    assert 1.0e6 <= count_parameters(raw) <= 3.5e6
    assert 1.0e6 <= count_parameters(spatial) <= 3.5e6
    assert 1.5 <= receptive_seconds(raw) == receptive_seconds(spatial) <= 2.5
    # the only difference is the input width of the first normalisation and bottleneck
    names = {n for n, _ in raw.named_parameters()}
    assert names == {n for n, _ in spatial.named_parameters()}
    differing = {n for n, p in raw.named_parameters() if p.shape != dict(spatial.named_parameters())[n].shape}
    assert differing == {"norm.norm.weight", "norm.norm.bias", "bottleneck.weight"}


def test_snr_loss_is_scale_sensitive():
    t = torch.randn(2, 2, 1000)
    assert float(snr_loss(t, t)) < -60
    assert float(snr_loss(0.5 * t, t)) == pytest.approx(-20 * np.log10(2), abs=1e-3)


def test_spatial_features_use_only_past_samples():
    x = torch.randn(1, 2, STRIDE * 64, dtype=torch.float64)
    w = torch.hann_window(tasnet.SPATIAL_WIN, periodic=True, dtype=torch.float64)
    frames = x.shape[-1] // STRIDE
    k = STRIDE * 30 + 5
    y = x.clone()
    y[..., k:] = 0
    a, b = tasnet.spatial_features(x, w, frames), tasnet.spatial_features(y, w, frames)
    last_clean = (k - STRIDE) // STRIDE  # frame t ends on sample tS + S - 1 < k
    np.testing.assert_array_equal(a[..., :last_clean + 1].numpy(), b[..., :last_clean + 1].numpy())


def test_speaker_split_excludes_every_evaluation_speaker(tmp_path):
    from aar_pilot.tasnet_data import speaker_split

    splits = {"train": [f"p{i:03d}" for i in range(1, 90)],
              "validation": [f"p{i:03d}" for i in range(90, 102)],
              "test": [f"p{i:03d}" for i in range(102, 108)]}
    manifest = tmp_path / "scenes.json"
    manifest.write_text(json.dumps({"summary": {"splits": splits}}))
    run = ROOT / "runs/validation-lowlat-64/manifest.json"
    split = speaker_split(manifest, run)
    assert len(split["validation_dyad_speakers"]) == 6
    assert not set(split["train"]) & set(split["forbidden"])
    assert not set(split["internal_validation"]) & set(split["forbidden"])
    bad = dict(splits, train=splits["train"] + ["p090"])
    manifest.write_text(json.dumps({"summary": {"splits": bad}}))
    with pytest.raises(ValueError):
        speaker_split(manifest, run)
