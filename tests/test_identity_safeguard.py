"""AuxIVA identity safeguard and calibration parameter (diagnostic-005)."""
import numpy as np
import pytest

from aar_pilot import separator as sep

ATOL = 5e-12
TAPS = ((np.array([1., 0.2]), np.array([0.4, 0.01])),
        (np.array([0.15, 0.0]), np.array([0., 1.])))


def templates(n_fft):
    return sep.hrir_templates(*TAPS, n_fft)


def scripted(sequence):
    """assign_by_spatial_templates replacement returning a fixed label sequence."""
    calls = []

    def label(matrix, *_):
        value = sequence[min(len(calls), len(sequence) - 1)]
        calls.append(value)
        return value, {"assignment_costs_dB_identity_swap": [0.0, 2.0], "margin_dB": 2.0}
    return label, calls


@pytest.mark.parametrize("n_fft", [512, 128, 64])
def test_default_is_bit_identical_to_explicit_defaults(n_fft):
    config = sep.make_config(n_fft)
    mix = np.random.default_rng(n_fft).normal(size=(40 * config.hop + 7, 2))
    calibration = 6 * config.hop / config.sample_rate
    for method in ("MASK", "AUXIVA"):
        plain = sep.separate(mix, templates(n_fft), method, config, calibration_seconds=calibration)
        off = sep.separate(mix, templates(n_fft), method, config, calibration_seconds=calibration,
                           recheck_seconds=None)
        np.testing.assert_array_equal(plain.objects, off.objects)
        assert plain.identity_decision == off.identity_decision
        assert "safeguard" not in off.identity_decision


def test_agreeing_rechecks_change_nothing(monkeypatch):
    config = sep.make_config(64)
    h = config.hop
    label, calls = scripted([(0, 1)])
    monkeypatch.setattr(sep, "assign_by_spatial_templates", label)
    mix = np.random.default_rng(5).normal(size=(80 * h, 2))
    cal = 10 * h / config.sample_rate
    base = sep.separate(mix, templates(64), "AUXIVA", config, calibration_seconds=cal)
    guarded = sep.separate(mix, templates(64), "AUXIVA", config, calibration_seconds=cal,
                           recheck_seconds=5 * h / config.sample_rate)
    np.testing.assert_array_equal(base.objects, guarded.objects)
    safeguard = guarded.identity_decision["safeguard"]
    assert safeguard["switches"] == [] and safeguard["checks"] == len(safeguard["rechecks"]) > 0


def test_hysteresis_isolated_disagreement_does_not_swap(monkeypatch):
    config = sep.make_config(64)
    h = config.hop
    # decision, then: disagree, agree, disagree, ambiguous, disagree, agree ...
    label, _ = scripted([(0, 1), (1, 0), (0, 1), (1, 0), None, (1, 0), (0, 1)])
    monkeypatch.setattr(sep, "assign_by_spatial_templates", label)
    mix = np.random.default_rng(6).normal(size=(80 * h, 2))
    out = sep.separate(mix, templates(64), "AUXIVA", config, calibration_seconds=10 * h / config.sample_rate,
                       recheck_seconds=5 * h / config.sample_rate)
    assert out.identity_decision["safeguard"]["switches"] == []
    assert {row["components_for_A_B"] for row in out.trace if row["used_for_reinforcement"]} == {(0, 1)}


def test_two_consecutive_disagreements_swap_from_that_emission_on(monkeypatch):
    config = sep.make_config(64)
    h = config.hop
    label, _ = scripted([(0, 1), (0, 1), (1, 0), (1, 0), (1, 0)])
    monkeypatch.setattr(sep, "assign_by_spatial_templates", label)
    mix = np.random.default_rng(7).normal(size=(80 * h, 2))
    cal_end, every = 10 * h, 5 * h
    out = sep.separate(mix, templates(64), "AUXIVA", config, calibration_seconds=cal_end / config.sample_rate,
                       recheck_seconds=every / config.sample_rate)
    switches = out.identity_decision["safeguard"]["switches"]
    swap_at = cal_end + 3 * every
    assert switches == [dict(sample=swap_at, previous=(0, 1), new=(1, 0), margin_dB=2.0)]
    for row in out.trace:
        if row["used_for_reinforcement"]:
            expected = (1, 0) if row["emission_start"] >= swap_at else (0, 1)
            assert row["components_for_A_B"] == expected
    # Before the swap the output is exactly the unguarded one; afterwards the sources trade places.
    label2, _ = scripted([(0, 1)])
    monkeypatch.setattr(sep, "assign_by_spatial_templates", label2)
    base = sep.separate(mix, templates(64), "AUXIVA", config, calibration_seconds=cal_end / config.sample_rate)
    np.testing.assert_array_equal(out.objects[:swap_at], base.objects[:swap_at])
    np.testing.assert_array_equal(out.objects[swap_at:, 0], base.objects[swap_at:, 1])


def test_ambiguous_first_decision_is_adopted_after_confirmation(monkeypatch):
    config = sep.make_config(64)
    h = config.hop
    label, _ = scripted([None, (1, 0), (1, 0)])
    monkeypatch.setattr(sep, "assign_by_spatial_templates", label)
    mix = np.random.default_rng(8).normal(size=(60 * h, 2))
    out = sep.separate(mix, templates(64), "AUXIVA", config, calibration_seconds=10 * h / config.sample_rate,
                       recheck_seconds=5 * h / config.sample_rate)
    assert out.identity_decision["status"] == "ambiguous"
    assert out.identity_decision["safeguard"]["switches"][0]["new"] == (1, 0)
    assert out.first_available_sample == 20 * h


@pytest.mark.parametrize("n_fft", [128, 64])
def test_prefix_invariance_with_safeguard_around_a_swap(monkeypatch, n_fft):
    """Changing the future never alters past output, even when the swap depends on it."""
    config = sep.make_config(n_fft)
    h = config.hop
    rng = np.random.default_rng(n_fft + 1)
    x = rng.normal(size=(70 * h + 13, 2))
    cal = 8 * h / config.sample_rate
    every = 4 * h / config.sample_rate
    whole = sep.separate(x, templates(n_fft), "AUXIVA", config, calibration_seconds=cal, recheck_seconds=every)
    for boundary in (8 * h, 16 * h + 5, 24 * h, 40 * h + 9):
        changed = x.copy()
        changed[boundary:] = rng.normal(size=changed[boundary:].shape)
        modified = sep.separate(changed, templates(n_fft), "AUXIVA", config, calibration_seconds=cal,
                                recheck_seconds=every)
        np.testing.assert_allclose(modified.objects[:boundary], whole.objects[:boundary], rtol=0, atol=ATOL)
        before = [s for s in whole.identity_decision["safeguard"]["switches"] if s["sample"] < boundary]
        assert before == [s for s in modified.identity_decision["safeguard"]["switches"]
                          if s["sample"] < boundary]


def test_prefix_invariance_with_scripted_swap(monkeypatch):
    config = sep.make_config(64)
    h = config.hop
    rng = np.random.default_rng(11)
    x = rng.normal(size=(60 * h, 2))
    cal, every = 8 * h, 4 * h
    swap_at = cal + 2 * every

    def run(signal):
        label, _ = scripted([(0, 1), (1, 0), (1, 0), (1, 0)])
        monkeypatch.setattr(sep, "assign_by_spatial_templates", label)
        return sep.separate(signal, templates(64), "AUXIVA", config, calibration_seconds=cal / config.sample_rate,
                            recheck_seconds=every / config.sample_rate)

    whole = run(x)
    assert whole.identity_decision["safeguard"]["switches"][0]["sample"] == swap_at
    for boundary in (swap_at - 3, swap_at, swap_at + h + 1):
        changed = x.copy()
        changed[boundary:] = rng.normal(size=changed[boundary:].shape)
        np.testing.assert_allclose(run(changed).objects[:boundary], whole.objects[:boundary], rtol=0, atol=ATOL)


def test_invalid_safeguard_parameters():
    mix = np.zeros((40 * 32, 2))
    with pytest.raises(ValueError):
        sep.separate(mix, templates(64), "AUXIVA", sep.make_config(64), recheck_seconds=0.0)
    with pytest.raises(ValueError):
        sep.separate(mix, templates(64), "AUXIVA", sep.make_config(64), recheck_seconds=0.5, recheck_confirm=0)


@pytest.mark.parametrize("n_fft", [512, 128, 64])
def test_default_matches_pre_safeguard_implementation(tmp_path, n_fft):
    """Default output equals the separator at cd91491 (before diagnostic-005), bit for bit."""
    import importlib.util
    import subprocess
    from pathlib import Path

    root = Path(sep.__file__).resolve().parents[1]
    try:
        source = subprocess.check_output(["git", "-C", str(root), "show", "cd91491:aar_pilot/separator.py"],
                                         text=True, timeout=10)
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("reference revision not available")
    path = tmp_path / "separator_cd91491.py"
    path.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("separator_cd91491", path)
    old = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name] = old
    try:
        spec.loader.exec_module(old)
    except Exception:
        sys.modules.pop(spec.name, None)
        raise
    config = sep.make_config(n_fft)
    mix = np.random.default_rng(1000 + n_fft).normal(size=(60 * config.hop + 3, 2))
    cal = 9 * config.hop / config.sample_rate
    for method in ("MASK", "AUXIVA"):
        new = sep.separate(mix, templates(n_fft), method, config, calibration_seconds=cal)
        ref = old.separate(mix, templates(n_fft), method, old.make_config(n_fft), calibration_seconds=cal)
        np.testing.assert_array_equal(new.objects, ref.objects)
        assert new.identity_decision == ref.identity_decision
        assert [{k: v for k, v in r.items()} for r in new.trace] == ref.trace
