import numpy as np
import pytest

from aar_pilot import diagnostics as diag


def test_nominal_delay_grid_is_explicit():
    expected = {0.0: 0, 0.5: 22, 1.0: 44, 2.0: 88, 3.0: 132, 4.0: 176,
                5.8: 256, 8.0: 353, 11.61: 512, 17.415: 768}
    assert {value: diag.ms_to_samples(value, 44100) for value in expected} == expected


def test_shift_preserves_prefix_and_zero_pads():
    x = np.arange(10, dtype=float)[:, None]
    y = diag.shift(x, 3)
    np.testing.assert_array_equal(y[:3], 0)
    np.testing.assert_array_equal(y[3:], x[:7])
    np.testing.assert_array_equal(diag.shift(x, 0), x)
    with pytest.raises(ValueError):
        diag.shift(x, -1)


def test_gate_uses_only_reinforced_blocks_and_clips():
    blocks = [
        {"emission_start": 0, "emission_stop_exclusive": 4, "used_for_reinforcement": False},
        {"emission_start": 4, "emission_stop_exclusive": 8, "used_for_reinforcement": True},
        {"emission_start": 8, "emission_stop_exclusive": 12, "used_for_reinforcement": True},
        {"emission_start": 12, "emission_stop_exclusive": 40, "used_for_reinforcement": False},
    ]
    gate = diag.gate_from_blocks(blocks, 10)
    np.testing.assert_array_equal(gate, [False]*4 + [True]*6)


def test_gated_oracle_reduces_to_direct_or_full_oracle():
    rng = np.random.default_rng(7)
    a = rng.normal(size=(32, 2))
    b = rng.normal(size=(32, 2))
    direct = a + b
    gains = (3.1622776601683795, 1.0517362069155876)
    delay = 5
    full = diag.oracle(direct, a, b, gains, delay)
    np.testing.assert_allclose(
        diag.gated_oracle(direct, a, b, gains, delay, np.ones(32, dtype=bool)),
        full, atol=0, rtol=0)
    np.testing.assert_allclose(
        diag.gated_oracle(direct, a, b, gains, delay, np.zeros(32, dtype=bool)),
        direct, atol=0, rtol=0)


def test_gated_oracle_matches_manual_expression():
    rng = np.random.default_rng(8)
    a = rng.normal(size=(16, 2))
    b = rng.normal(size=(16, 2))
    direct = a + b
    gains = (2.5, 0.8)
    gate = np.array([False]*5 + [True]*6 + [False]*5)
    delay = 3
    expected = (direct + (gains[0]-1) * gate[:, None] * diag.shift(a, delay)
                + (gains[1]-1) * gate[:, None] * diag.shift(b, delay))
    np.testing.assert_allclose(
        diag.gated_oracle(direct, a, b, gains, delay, gate), expected,
        atol=0, rtol=0)


def test_decomposition_closure_is_exact_for_float_scores():
    split = diag.decomposition(0.612, 0.640, 0.622)
    assert split["closure_error"] == 0.0
    assert split["L_gate"] == pytest.approx(-0.028)
    assert split["L_est"] == pytest.approx(0.018)
    assert split["L_residual"] == pytest.approx(-0.010)


def test_comb_response_extrema_and_gain():
    fs, delay, gain = 44100, 768, 3.1622776601683795
    frequencies = np.array([0.0, fs / (2 * delay), fs / delay])
    response = diag.comb_response(frequencies, fs, delay, gain)
    assert np.abs(response[0]) == pytest.approx(gain)
    assert np.abs(response[1]) == pytest.approx(abs(2.0 - gain))
    assert np.abs(response[2]) == pytest.approx(gain)


def test_spectral_distance_self_is_zero_and_scale_is_absolute():
    rng = np.random.default_rng(9)
    x = rng.normal(size=(4096, 2))
    self_distance = diag.log_spectral_distance(x, x, 44100)
    assert self_distance["mean_db"] == pytest.approx(0.0, abs=1e-10)
    scale_distance = diag.log_spectral_distance(x, 2.0 * x, 44100)
    assert scale_distance["mean_db"] == pytest.approx(20.0 * np.log10(2.0), abs=1e-6)


def test_compose_scaled_endpoints_and_relative_gains():
    rng = np.random.default_rng(11)
    a = rng.normal(size=(64, 2))
    b = rng.normal(size=(64, 2))
    direct = a + b
    gains = (3.0, 1.05)
    np.testing.assert_allclose(
        diag.compose_scaled(direct, a, b, gains, 7, 0.0), direct, atol=0, rtol=0)
    np.testing.assert_allclose(
        diag.compose_scaled(direct, a, b, gains, 7, 1.0),
        diag.oracle(direct, a, b, gains, 7), atol=1e-12, rtol=1e-12)
    scaled = diag.compose_scaled(direct, a, b, gains, 7, 0.5)
    expected = (direct + 0.5 * ((gains[0] - 1) * diag.shift(a, 7)
                                + (gains[1] - 1) * diag.shift(b, 7)))
    np.testing.assert_allclose(scaled, expected, atol=0, rtol=0)


def test_levels_report_peak_rms_and_clipping():
    t = np.arange(4410) / 44100.0
    tone = np.stack([0.5 * np.sin(2 * np.pi * 440 * t)] * 2, axis=1)
    info = diag.levels(tone)
    assert info["peak"] == pytest.approx(0.5, abs=1e-3)
    assert info["rms"] == pytest.approx(0.5 / np.sqrt(2), abs=1e-3)
    assert info["fraction_abs_ge_1"] == 0.0
    hot = 3.0 * tone
    assert diag.levels(hot)["fraction_abs_ge_1"] > 0.5


def test_best_energy_lag_recovers_known_delay():
    rng = np.random.default_rng(12)
    x = rng.normal(size=(4096, 2))
    for delay in (0, 5, 37, 300):
        assert diag.best_energy_lag(x, diag.shift(x, delay), max_lag=400) == delay


def test_power_spectrum_shape_and_band_means():
    rng = np.random.default_rng(10)
    spectrum, frequencies = diag.power_spectrum(
        rng.normal(size=(4096, 2)), 44100, n_fft=2048, hop=512)
    assert spectrum.shape == (1025, 2)
    assert frequencies[0] == 0.0
    centres = diag.third_octave_centres()
    bands = diag.band_means(np.ones_like(frequencies), frequencies, centres)
    assert np.all(np.isfinite(bands))
