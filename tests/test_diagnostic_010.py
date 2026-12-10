"""diagnostic-010: blocking-matrix reference, small variants, mismatch geometry."""
import hashlib
import json
from argparse import Namespace

import numpy as np
import pytest
import soundfile as sf
import torch

from aar_pilot import evaluate_tasnet as ev
from aar_pilot.render_mismatch import target_azimuth
from aar_pilot.tasnet import (DELIVERY, STRIDE, VARIANTS, blocking_reference, build_model,
                              count_parameters, receptive_seconds)

TINY = dict(n_basis=16, bottleneck=8, hidden=16, blocks=3, repeats=2)


def _hrir(k=64, seed=0):
    rng = np.random.default_rng(seed)
    decay = np.exp(-np.arange(k) / 12)
    return torch.from_numpy(rng.normal(size=(2, k)) * decay)


def _image(s, h):
    return np.stack([np.convolve(s, h[i].numpy())[:len(s)] for i in range(2)])


def test_blocking_reference_cancels_the_look_direction_exactly():
    h = _hrir()
    s = np.random.default_rng(1).normal(size=4000)
    x = torch.from_numpy(_image(s, h))[None]
    u = blocking_reference(x, h)
    assert u.shape == (1, 1, 4000)
    assert float(u.abs().max()) < 1e-12 * float(x.abs().max())
    # another direction does not cancel
    other = torch.from_numpy(_image(s, _hrir(seed=2)))[None]
    assert float(blocking_reference(other, h).square().mean()) > 1e-3 * float(other.square().mean())


def test_blocking_reference_is_causal():
    h = _hrir()
    x = torch.randn(1, 2, 3000, dtype=torch.float64)
    y = x.clone()
    y[..., 1500:] += 1.0
    np.testing.assert_array_equal(blocking_reference(x, h)[..., :1500].numpy(),
                                  blocking_reference(y, h)[..., :1500].numpy())


@pytest.mark.parametrize("phase", [0, 1, STRIDE - 1])
def test_reference_network_delivered_stream_ignores_future_samples(phase):
    torch.manual_seed(3)
    model = build_model("small-ref", TINY, _hrir()).double().eval()
    x = torch.randn(1, 2, STRIDE * 120, dtype=torch.float64)
    k = STRIDE * 60 + phase
    y = x.clone()
    y[..., k:] += torch.randn_like(y[..., k:])
    with torch.no_grad():
        a, b = model.deliver(x), model.deliver(y)
    np.testing.assert_array_equal(a[..., :k].numpy(), b[..., :k].numpy())
    assert not torch.equal(a[..., k + DELIVERY:], b[..., k + DELIVERY:])


def test_small_variants_match_the_preregistered_budget():
    raw = build_model("raw")
    small_raw, small_ref = build_model("small-raw"), build_model("small-ref", reference=_hrir(294))
    assert count_parameters(raw) == 2_921_655  # diagnostic-008 model unchanged
    assert count_parameters(small_raw) <= count_parameters(raw) / 5
    assert receptive_seconds(small_raw) == receptive_seconds(small_ref)
    # the only differences: the third encoder and the input width of norm + bottleneck
    a, b = dict(small_raw.named_parameters()), dict(small_ref.named_parameters())
    assert set(b) - set(a) == {"ref_encoder.weight"}
    assert {n for n in a if a[n].shape != b[n].shape} == {"norm.norm.weight", "norm.norm.bias", "bottleneck.weight"}
    with pytest.raises(ValueError):
        build_model("small-ref")
    with pytest.raises(ValueError):
        build_model("small-raw", reference=_hrir())


def test_reference_hrirs_travel_with_the_checkpoint(tmp_path):
    from test_evaluate_tasnet import _fake_run

    run = tmp_path / "run"
    digest = _fake_run(run)
    torch.manual_seed(0)
    h = _hrir(50)
    model = build_model("small-ref", TINY, h)
    ckpt = tmp_path / "best.pt"
    torch.save(dict(model=model.state_dict(), config=dict(variant="small-ref", smoke=False, size=TINY,
                                                          reference_taps=50, delivery_samples=96),
                    epoch=1, val_loss=0.0), ckpt)
    loaded, _ = ev.load_model(ckpt, torch.device("cpu"))
    torch.testing.assert_close(loaded.reference, h.float())
    out = tmp_path / "inference"
    ev.infer(Namespace(checkpoint=ckpt, run=run, manifest_sha256=digest, output=out, cpu=True))
    assert json.loads((out / "manifest.json").read_text())["causality_check"]["ok"]


def test_mismatch_run_needs_no_declared_digest_but_frozen_run_does(tmp_path):
    from test_evaluate_tasnet import _fake_run

    run = tmp_path / "run"
    _fake_run(run)
    model = build_model("small-raw", TINY)
    ckpt = tmp_path / "best.pt"
    torch.save(dict(model=model.state_dict(), config=dict(variant="small-raw", smoke=False, size=TINY,
                                                          reference_taps=None, delivery_samples=96)), ckpt)
    with pytest.raises(ValueError):
        ev.infer(Namespace(checkpoint=ckpt, run=run, manifest_sha256=None, output=tmp_path / "a", cpu=True))
    manifest = json.loads((run / "manifest.json").read_text())
    (run / "manifest.json").write_text(json.dumps(manifest | dict(kind="diagnostic-010 mismatch",
                                                                   target_offset_deg=4.0)))
    ev.infer(Namespace(checkpoint=ckpt, run=run, manifest_sha256=None, output=tmp_path / "b", cpu=True))
    meta = json.loads((tmp_path / "b" / "manifest.json").read_text())
    assert meta["target_offset_deg"] == 4.0
    assert meta["run_manifest_sha256"] == hashlib.sha256((run / "manifest.json").read_bytes()).hexdigest()


def test_target_moves_towards_the_interferer():
    case = dict(case_id="c", side=-1, separation_deg=20,
                head_relative_sources=[dict(azimuth_deg=0.0), dict(azimuth_deg=-20.0)])
    assert target_azimuth(case, 4) == -4 and target_azimuth(case, 0) == 0
    assert target_azimuth(dict(case, side=1, head_relative_sources=[dict(azimuth_deg=0.0),
                                                                     dict(azimuth_deg=120.0)],
                               separation_deg=120), 10) == 10
    with pytest.raises(ValueError):
        target_azimuth(case, 20)


def test_old_checkpoints_still_load(tmp_path):
    """diagnostic-008 configs have no 'size' or 'reference_taps'."""
    from aar_pilot.train_tasnet import SMOKE
    model = build_model("spatial", SMOKE)
    ckpt = tmp_path / "old.pt"
    torch.save(dict(model=model.state_dict(), config=dict(variant="spatial", smoke=True, delivery_samples=96)), ckpt)
    loaded, _ = ev.load_model(ckpt, torch.device("cpu"))
    assert loaded.spatial and not loaded.use_reference
    assert set(VARIANTS) == {"raw", "spatial", "small-raw", "small-ref", "small-refmulti"}


def test_benefit_uses_frozen_unproc_when_recorded_and_fresh_otherwise(tmp_path):
    (tmp_path / "records").mkdir()
    (tmp_path / "records" / "a.json").write_text(json.dumps(dict(scores=dict(UNPROC=0.60))))
    (tmp_path / "records" / "b.json").write_text(json.dumps(dict(scores={})))
    scored = [dict(case_id=c, condition="UNPROC", Q=q) for c, q in (("a", 0.61), ("b", 0.70))]
    scored += [dict(case_id=c, condition=k, Q=0.8, **{"lambda": lam})
               for c in "ab" for k in ev.CONDITIONS for lam in ev.LAMBDAS]
    rows, unproc, check = ev.with_benefit(scored, tmp_path)
    assert unproc == {"a": 0.60, "b": 0.70} and check == {"a": pytest.approx(0.01)}
    assert {round(r["B"], 9) for r in rows if r["case_id"] == "a"} == {0.2}
    assert {round(r["B"], 9) for r in rows if r["case_id"] == "b"} == {0.1}
    with pytest.raises(ValueError):
        ev.with_benefit(scored[:-1], tmp_path)


def _fake_sampler(monkeypatch, jitter):
    from pathlib import Path

    from aar_pilot import tasnet_data as td

    monkeypatch.setattr(td, "speech_files", lambda ears, speakers: [Path(s) / "x.wav" for s in speakers])
    monkeypatch.setattr(td.SceneSampler, "_excerpt",
                        lambda self, rng, spk: rng.normal(size=self.n))
    rng = np.random.default_rng(3)
    hrirs = {float(a): [rng.normal(size=16), rng.normal(size=16)] for a in range(-178, 181, 2)}
    return td.SceneSampler(Path("ears"), ["p1", "p2", "p3"], hrirs, 7, segment_s=0.05,
                           target_jitter_deg=jitter)


def test_target_jitter_changes_only_the_target_direction(monkeypatch):
    plain, jit = _fake_sampler(monkeypatch, 0.0), _fake_sampler(monkeypatch, 4.0)
    assert plain.target_choices == [0.0] and jit.target_choices == [-4.0, -2.0, 0.0, 2.0, 4.0]
    seen = set()
    for i in range(40):
        mp, tp, meta_p = plain.scene(i)
        mj, tj, meta_j = jit.scene(i)
        seen.add(meta_j["target_azimuth_deg"])
        assert meta_p["target_azimuth_deg"] == 0.0
        assert {k: v for k, v in meta_p.items() if k != "target_azimuth_deg"} == \
            {k: v for k, v in meta_j.items() if k != "target_azimuth_deg"}
        assert np.allclose(mp - tp, mj - tj, rtol=0, atol=1e-5)  # interferer image untouched (float32 sum)
        if meta_j["target_azimuth_deg"] == 0.0:
            assert np.array_equal(tp, tj)
    assert seen == {-4.0, -2.0, 0.0, 2.0, 4.0}


def test_target_jitter_must_stay_inside_the_interferer_exclusion(monkeypatch):
    with pytest.raises(ValueError):
        _fake_sampler(monkeypatch, 10.0)


def test_multi_null_reference_cancels_each_of_its_directions():
    rng = np.random.default_rng(5)
    pairs = torch.stack([_hrir(48, seed) for seed in range(3)])      # (3, 2, K)
    for j in range(3):
        s = rng.normal(size=4000)
        x = torch.from_numpy(_image(s, pairs[j]))[None]
        u = blocking_reference(x, pairs)
        assert u.shape == (1, 3, 4000)
        assert float(u[0, j].abs().max()) < 1e-9 * float(x.abs().max())
        others = [i for i in range(3) if i != j]
        assert all(float(u[0, i].abs().max()) > 1e-3 for i in others)
        # one pair gives the single-reference result (multi-channel conv: same up to rounding)
        assert torch.allclose(blocking_reference(x, pairs[j]), u[:, j:j + 1], rtol=0, atol=1e-12)


def test_multi_null_network_is_causal_and_loads_from_its_checkpoint(tmp_path):
    pairs = torch.stack([_hrir(32, seed) for seed in range(5)])
    model = build_model("small-refmulti", TINY, pairs).eval()
    x = torch.randn(1, 2, 64 * STRIDE)
    y = torch.randn_like(x)
    cut = 40 * STRIDE
    y[..., :cut] = x[..., :cut]
    with torch.no_grad():
        a, b = model.deliver(x), model.deliver(y)
    assert torch.equal(a[..., :cut], b[..., :cut])
    from aar_pilot.train_tasnet import SMOKE  # noqa: F401
    config = dict(variant="small-refmulti", smoke=False, size=TINY, delivery_samples=DELIVERY,
                  reference_taps=32, reference_directions_deg=[-4.0, -2.0, 0.0, 2.0, 4.0])
    torch.save(dict(model=model.state_dict(), config=config), tmp_path / "best.pt")
    loaded, _ = ev.load_model(tmp_path / "best.pt", torch.device("cpu"))
    assert torch.equal(loaded.reference, pairs.float())
