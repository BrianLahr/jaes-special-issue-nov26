"""Low-latency FFT configurations: the 512/256 contract is unchanged, timing is exact."""
import numpy as np
import pytest

from aar_pilot import separator as sep
from aar_pilot.evaluation import delayed, reinforce

ATOL = 5e-12
TAPS = {
    0.0: (np.array([1., 0.2]), np.array([0.4, 0.01])),
    60.0: (np.array([0.15, 0.0]), np.array([0., 1.])),
}


def templates(n_fft):
    return sep.sampled_hrir_templates(*TAPS.values(), n_fft)[0]


def test_default_configuration_is_frozen_validation_002():
    assert sep.make_config(512) is sep.CONFIG
    mask, iva = sep.scaled_parameters(sep.CONFIG)
    assert mask == sep.MASK_PARAMETERS and iva == sep.IVA_PARAMETERS
    short = templates(512)
    np.testing.assert_array_equal(short, sep.hrir_templates(*TAPS.values(), 512))


@pytest.mark.parametrize("n_fft", [256, 128, 64])
def test_rescaled_parameters_preserve_durations(n_fft):
    config = sep.make_config(n_fft)
    mask, iva = sep.scaled_parameters(config)
    ratio = sep.REFERENCE_HOP // config.hop
    np.testing.assert_allclose(iva["beta"] ** ratio, sep.IVA_PARAMETERS["beta"], rtol=1e-12)
    np.testing.assert_allclose(mask["smoothing"] ** ratio, sep.MASK_PARAMETERS["smoothing"], rtol=1e-12)
    assert iva["update_every"] * config.hop == sep.IVA_PARAMETERS["update_every"] * sep.REFERENCE_HOP
    assert iva["warmup_frames"] * config.hop == sep.IVA_PARAMETERS["warmup_frames"] * sep.REFERENCE_HOP
    assert {k: v for k, v in mask.items() if k != "smoothing"} == {
        k: v for k, v in sep.MASK_PARAMETERS.items() if k != "smoothing"}


def test_long_hrir_templates_sample_the_full_dtft():
    rng = np.random.default_rng(297)
    pair_a = (rng.normal(size=297), rng.normal(size=296))
    pair_b = (rng.normal(size=297), rng.normal(size=296))
    with pytest.raises(ValueError):
        sep.hrir_templates(pair_a, pair_b, 128)
    sampled, policy = sep.sampled_hrir_templates(pair_a, pair_b, 128)
    assert policy == "dtft_sampled_from_512_point_rfft"
    omega = 2 * np.pi * np.arange(65) / 128
    for s, pair in enumerate((pair_a, pair_b)):
        for e, h in enumerate(pair):
            dtft = np.exp(-1j * np.outer(omega, np.arange(len(h)))) @ h
            np.testing.assert_allclose(sampled[s, :, e], dtft, atol=1e-10, rtol=0)


@pytest.mark.parametrize("n_fft", [128, 64])
@pytest.mark.parametrize("method", ["MASK", "AUXIVA"])
def test_low_latency_impulse_schedule(monkeypatch, n_fft, method):
    monkeypatch.setattr(sep, "assign_by_spatial_templates", lambda *args: ((0, 1), {}))
    config = sep.make_config(n_fft)
    n, h = config.n_fft, config.hop
    mix = np.zeros((40 * h + 17, 2))
    impulse = 30 * h + 5
    mix[0] = (0.2, 0.1)
    mix[impulse] = (1.0, 0.7)
    raw = sep.separate(mix, templates(n), method, config, calibration_seconds=h / config.sample_rate)
    assert raw.delay_samples == n
    np.testing.assert_allclose(raw.objects.sum(axis=1), delayed(mix, n), atol=ATOL, rtol=0)
    raw.block_ms[:] = 0
    out = sep.with_compute_slot(raw, config)
    assert out.delay_samples == n + h
    np.testing.assert_allclose(out.objects.sum(axis=1), delayed(mix, n + h), atol=ATOL, rtol=0)
    assert np.argmax(out.objects.sum(axis=1)[:, 0]) == impulse + n + h


@pytest.mark.parametrize("method", ["MASK", "AUXIVA"])
def test_low_latency_prefix_invariance(method):
    config = sep.make_config(64)
    h = config.hop
    x = np.random.default_rng(64).normal(size=(120 * h + 9, 2))
    calibration = 60 * h / config.sample_rate
    whole = sep.separate(x, templates(64), method, config, calibration_seconds=calibration)
    cut = 90 * h
    prefix = sep.separate(x[:cut], templates(64), method, config, calibration_seconds=calibration)
    emitted = cut  # samples already emitted when only the prefix has been received
    np.testing.assert_array_equal(whole.objects[:emitted], prefix.objects[:emitted])


def test_keep_policy_retains_late_blocks_and_flags_them():
    config = sep.make_config(128)
    h = config.hop
    mix = np.random.default_rng(7).normal(size=(20 * h + 3, 2))
    raw = sep.separate(mix, templates(128), "MASK", config)
    raw.block_ms[:] = 0
    raw.block_ms[5] = 10 * h * 1000 / config.sample_rate
    dropped = sep.with_compute_slot(raw, config)
    kept = sep.with_compute_slot(raw, config, drop_late=False)
    assert dropped.trace[5]["deadline_fallback"] and not dropped.trace[5]["used_for_reinforcement"]
    assert "deadline_overrun_kept" not in dropped.trace[5]
    assert kept.trace[5]["deadline_overrun_kept"] and kept.trace[5]["used_for_reinforcement"]
    assert not kept.trace[5]["deadline_fallback"]
    region = slice(kept.trace[5]["emission_start"], kept.trace[5]["emission_stop_exclusive"])
    np.testing.assert_array_equal(reinforce(mix, dropped.objects, (3, 2))[region], mix[region])
    np.testing.assert_allclose(kept.objects.sum(axis=1)[region], delayed(mix, 128 + h)[region],
                               atol=ATOL, rtol=0)
