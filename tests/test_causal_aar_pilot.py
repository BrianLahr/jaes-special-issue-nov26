import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

from aar_pilot import separator as sep
from aar_pilot.evaluation import contrasts, delayed, reinforce
from aar_pilot.run import select_validation_dyads

# Float64 FFT/WOLA error permits accumulated roundoff, not a sample shift.
ATOL = 5e-12
CFG = sep.CONFIG
H, N = CFG.hop, CFG.n_fft
TAPS = {
    0.0: (np.array([1., 0.2]), np.array([0.4, 0.01])),
    60.0: (np.array([0.15, 0.0]), np.array([0., 1.])),
}


def templates():
    return sep.hrir_templates(*TAPS.values(), CFG.n_fft)


@pytest.mark.parametrize("method", ["MASK", "AUXIVA"])
@pytest.mark.parametrize("phase", [0, 1, H-1])
def test_impulse_and_full_block_schedule(monkeypatch, method, phase):
    monkeypatch.setattr(sep, "assign_by_spatial_templates", lambda *args: ((0, 1), {}))
    mix = np.zeros((18*H+17, 2))
    impulse = 4*H+phase
    mix[0] = (0.2, 0.1)
    mix[impulse] = (1.0, 0.7)
    out = sep.separate(mix, templates(), method, calibration_seconds=H/CFG.sample_rate)
    assert out.delay_samples == N
    rendered = out.objects.sum(axis=1)
    np.testing.assert_allclose(rendered, delayed(mix, N), atol=ATOL, rtol=0)
    assert np.argmax(rendered[:, 0]) == impulse+N
    for row in out.trace:
        assert row["emission_start"] == row["last_required_input_sample"]+1
        assert row["emission_start"]-row["nominal_start"] == N


def test_boundary_normalization_and_truncation():
    rng = np.random.default_rng(89)
    mix = rng.normal(size=(9*H+13, 2))
    engine = sep.SpatialMask(CFG, templates())
    raw, _, _ = sys.modules["jaes_causal_separators"].stream(mix, engine)
    np.testing.assert_allclose(raw[H:H+len(mix)].sum(axis=1), mix, atol=ATOL, rtol=0)
    y = sep.separate(mix, templates(), "MASK").objects.sum(axis=1)
    np.testing.assert_allclose(y, delayed(mix, N), atol=ATOL, rtol=0)


def test_reserved_compute_hop_and_overrun_fallback():
    mix = np.random.default_rng(906).normal(size=(9*H+11, 2))
    raw = sep.separate(mix, templates(), "MASK")
    raw.block_ms[:] = 0
    clean = sep.with_compute_slot(raw)
    assert clean.delay_samples == N+H and clean.first_available_sample == N+H
    np.testing.assert_allclose(clean.objects.sum(axis=1), delayed(mix, N+H), atol=ATOL, rtol=0)
    raw.block_ms[2] = 2*H*1000/CFG.sample_rate
    late = sep.with_compute_slot(raw)
    trace = late.trace[2]
    assert trace["deadline_fallback"] and not trace["used_for_reinforcement"]
    assert trace["compute_start"] == trace["last_required_input_sample"]+1
    assert trace["compute_deadline"] == trace["emission_start"]
    region = slice(trace["emission_start"], trace["emission_stop_exclusive"])
    np.testing.assert_array_equal(reinforce(mix, late.objects, (3, 2))[region], mix[region])


@pytest.mark.parametrize("method", ["MASK", "AUXIVA"])
def test_prefix_invariance_including_transition(method):
    length = 14*H+97
    rng = np.random.default_rng(314)
    x = rng.normal(size=(length, 2))
    calibration = 5*H/CFG.sample_rate
    whole = sep.separate(x, templates(), method, calibration_seconds=calibration)
    for boundary in (4*H+19, 5*H, 5*H+91, 10*H+33):
        changed = x.copy()
        changed[boundary:] = rng.normal(size=changed[boundary:].shape)
        modified = sep.separate(changed, templates(), method, calibration_seconds=calibration)
        np.testing.assert_allclose(modified.objects[:boundary], whole.objects[:boundary], rtol=0, atol=ATOL)
        assert ([r for r in modified.trace if r["emission_start"] < boundary]
                == [r for r in whole.trace if r["emission_start"] < boundary])
        # Treat compute availability as a fixed replay schedule in this test.
        whole.block_ms[:] = modified.block_ms[:] = 0
        first, second = sep.with_compute_slot(whole), sep.with_compute_slot(modified)
        np.testing.assert_allclose(first.objects[:boundary], second.objects[:boundary], rtol=0, atol=ATOL)


def test_initialization_one_attempt_and_no_retroactive_labels(monkeypatch):
    calls = []

    def label(matrix, *_):
        calls.append(matrix)
        return (1, 0), {}

    monkeypatch.setattr(sep, "assign_by_spatial_templates", label)
    mix = np.random.default_rng(2).normal(size=(12*H, 2))
    calibration = (3*H+1)/CFG.sample_rate
    out = sep.separate(mix, templates(), "AUXIVA", calibration_seconds=calibration)
    assert len(calls) == 1 and out.first_available_sample == 4*H
    assert out.trace[2]["components_for_A_B"] is None
    assert out.trace[3]["components_for_A_B"] == (1, 0)
    np.testing.assert_array_equal(reinforce(mix, out.objects, (2, 1))[:4*H], mix[:4*H])
    assert np.any(out.objects[4*H:] != 0)


def test_ambiguous_and_silent_prefix():
    mix = np.random.default_rng(17).normal(size=(24*H, 2))
    duplicate = np.stack([templates()[0]]*2)
    out = sep.separate(mix, duplicate, "AUXIVA", calibration_seconds=7*H/CFG.sample_rate)
    assert out.identity_decision["status"] == "ambiguous"
    assert out.first_available_sample is None
    np.testing.assert_array_equal(reinforce(mix, out.objects, (3, 1)), mix)
    mix[:7*H] = 0
    out = sep.separate(mix, templates(), "AUXIVA", calibration_seconds=7*H/CFG.sample_rate)
    assert out.identity_decision["status"] == "silent_prefix"
    assert out.first_available_sample is None
    for method in ("MASK", "AUXIVA"):
        out = sep.separate(np.zeros_like(mix), templates(), method, calibration_seconds=7*H/CFG.sample_rate)
        assert not np.any(out.objects)


def test_swap_template_labels():
    x = np.random.default_rng(92).normal(size=(13*H, 2))
    t = templates()
    expected = sep.separate(x, t, "MASK").objects
    np.testing.assert_allclose(sep.separate(x, t[::-1], "MASK").objects[:, ::-1],
                               expected, rtol=0, atol=ATOL)
    mixing = np.moveaxis(t, 0, -1)
    assert sep.assign_by_spatial_templates(mixing, t)[0] == (0, 1)
    assert sep.assign_by_spatial_templates(mixing[..., ::-1], t)[0] == (1, 0)


@pytest.mark.parametrize("method", ["MASK", "AUXIVA"])
def test_adapter_ignores_clean_stems(tmp_path, monkeypatch, method):
    x = np.random.default_rng(66).normal(size=(13*H, 2))
    metadata = dict(receiver_indices_LR=[0, 1], head_relative_sources=[
        dict(azimuth_deg=0.0, sofa_position_index=45), dict(azimuth_deg=60.0, sofa_position_index=75)])
    spatial = dict(receiver_indices_LR=[0, 1], source_positions=metadata["head_relative_sources"])
    sf.write(tmp_path/"mixture.wav", x, CFG.sample_rate, subtype="DOUBLE")
    original = sep.separate
    monkeypatch.setattr(sep, "separate", lambda *args: original(*args, calibration_seconds=4*H/CFG.sample_rate))
    clean = tmp_path/"source_A.wav"
    clean.write_bytes(b"must never be opened by inference")
    one = sep.infer_scene(tmp_path, metadata, TAPS, spatial, method)
    clean.unlink()
    two = sep.infer_scene(tmp_path, metadata, TAPS, spatial, method)
    np.testing.assert_array_equal(one.objects, two.objects)
    assert one.trace == two.trace


def test_unity_and_delayed_oracle_direct_clock():
    a = np.zeros((36, 2))
    b = a.copy()
    a[1] = (1, 0.5)
    b[2] = (3, 4)
    direct = a+b
    sources = np.stack((a, b), axis=1)
    np.testing.assert_array_equal(reinforce(direct, delayed(sources, 8), (1, 1)), direct)
    y = reinforce(direct, delayed(sources, 8), (3, 2))
    np.testing.assert_array_equal(y[:8], direct[:8])
    np.testing.assert_array_equal(y[8:], 2*a[:-8]+b[:-8])
    assert contrasts(0.6, 0.7, 0.8, 0.9)["L_delay"] < 0


def test_validation_selection_never_checks_test_availability():
    scenes = [dict(id=str(i), split=split, speaker_A=a, speaker_B=b)
              for i, (split, a, b) in enumerate((("test", "az", "bz"), ("validation", "a", "b"),
                    ("validation", "b", "c"), ("validation", "c", "d"), ("validation", "e", "f")))]

    def available(item):
        assert item["split"] == "validation"
        return True

    assert [s["id"] for s in select_validation_dyads(scenes, set("abcdef"), available)] == ["1", "3", "4"]


def test_parity_with_official_evaluator(tmp_path, monkeypatch):
    from aar_pilot.run import verify_parent

    verify_parent(Path(os.environ["AAR_PARENT"]))
    from aar_benchmark import pipeline

    # The desktop lacks pyClarity. Only its scoring call is stubbed here;
    # the actual pinned evaluator reads WAVs, applies its gains, and writes output.
    monkeypatch.setattr(pipeline, "binaural_intelligibility_metrics", lambda *args: {})
    rng = np.random.default_rng(11)
    scene = tmp_path/"run"/"scenes"/"validation_0001"
    scene.mkdir(parents=True)
    estimates = tmp_path/"estimates"/scene.name
    estimates.mkdir(parents=True)
    a, b = rng.normal(scale=0.02, size=(2, 30_000, 2))
    source_images = delayed(np.stack((a,b), axis=1), N+H)
    for path, value in [(scene/"source_A.wav", a), (scene/"source_B.wav", b),
                        (estimates/"estimate_A.wav", source_images[:, 0]),
                        (estimates/"estimate_B.wav", source_images[:, 1])]:
        sf.write(path, value, CFG.sample_rate, subtype="DOUBLE")
    metadata = dict(split="validation", head_yaw_deg=0, source_a_azimuth_deg=0,
                    source_b_azimuth_deg=60)
    (scene/"scene.json").write_text(json.dumps(metadata))
    (estimates/"result.json").write_text(json.dumps(dict(
        output_kind=sep.KINDS["AUXIVA"], model_revision="synthetic", delay_samples=N+H,
        sample_rate_hz=CFG.sample_rate)))
    config = SimpleNamespace(audio=SimpleNamespace(sample_rate_hz=CFG.sample_rate),
        attention=SimpleNamespace(sigma_deg=24., maximum_gain_db=10., head_yaw_mode="source_a"),
        sigma_intelligibility=SimpleNamespace(mbstoi_grid_coarseness=1))
    pipeline.evaluate_separator(config, tmp_path/"run", "AUXIVA", estimates.parent)
    ga, gb, _ = pipeline._scene_gains(config, metadata)
    actual, _ = sf.read(tmp_path/"run"/"separators"/"AUXIVA"/scene.name/"output.wav", dtype="float32")
    expected = reinforce(a+b, source_images, (ga,gb)).astype(np.float32)
    # Same computation, compared after exactly the same float32 WAV quantization.
    np.testing.assert_array_equal(actual, expected)
