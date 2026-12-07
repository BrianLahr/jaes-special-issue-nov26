"""Oracle tolerance surface (diagnostic-006/007) and equivalent-leakage measurement."""
import json
import math
import os
import sys
from pathlib import Path

import numpy as np
import pytest

from aar_pilot import diagnose_surface as surf
from aar_pilot import measure_leakage as leak
from aar_pilot.evaluation import delayed, reinforce

ROOT = Path(__file__).resolve().parents[1]
PARENT = os.environ.get("AAR_PARENT")
needs_parent = pytest.mark.skipif(not PARENT, reason="AAR_PARENT not set")


def sources(seed=1, n=500):
    rng = np.random.default_rng(seed)
    a, b = rng.normal(scale=0.02, size=(2, n, 2))
    return a, b


def frozen_cases():
    return json.loads((ROOT / "runs/validation-lowlat-64/manifest.json").read_text(encoding="utf-8"))["cases"]


@pytest.fixture
def parent_path():
    sys.path.insert(0, str(Path(PARENT) / "src"))
    yield
    sys.path.remove(str(Path(PARENT) / "src"))


def test_plan_sizes_match_the_preregistered_grids():
    ids = [f"c{i}" for i in range(18)]
    assert len(surf.plan(ids, "surface")) == 18 * 10 * (7 + 2)
    assert len(surf.plan(ids, "leakage")) == 18 * 5 * 2 * 5


def test_no_leakage_oracle_reproduces_the_official_delayed_oracle_bit_for_bit():
    a, b = sources()
    gains = (3.1622776601683795, 1.0517362069155876)
    data = dict(a=a, b=b, direct=a + b, gains={10.0: gains})
    for delay in (0, 7, 96):
        item = dict(delay=delay, gain_db=10.0, leak_db=math.inf, only=False)
        expected = reinforce(a + b, delayed(np.stack((a, b), axis=1), delay), gains)
        np.testing.assert_array_equal(surf.waveform(data, item), expected)


def test_only_reinforcement_drops_the_direct_path():
    a, b = sources()
    gains = (3.0, 1.2)
    data = dict(a=a, b=b, direct=a + b, gains={10.0: gains})
    item = dict(delay=5, gain_db=10.0, leak_db=math.inf, only=True)
    expected = (gains[0] - 1) * delayed(a, 5) + (gains[1] - 1) * delayed(b, 5)
    np.testing.assert_array_equal(surf.waveform(data, item), expected)


@needs_parent
def test_leakage_matches_the_parent_oracle_convention(parent_path):
    from aar_benchmark.oracles import oracle_estimates

    a, b = sources(2)
    for leak_db, delay in ((30.0, 0), (10.0, 96), (5.0, 3), (math.inf, 11)):
        ea, eb = oracle_estimates(a, b, delay, leak_db)
        streams = surf.oracle_streams(a, b, delay, leak_db)
        np.testing.assert_array_equal(streams[:, 0], ea)
        np.testing.assert_array_equal(streams[:, 1], eb)


@needs_parent
def test_gaussian_law_at_10_db_reproduces_frozen_gains_and_scales_the_target(parent_path):
    for case in frozen_cases():
        assert list(surf.case_gains(case, 10.0)) == list(case["gains"])
        for gain_db in (6.0, 14.5, 20.0):
            g_a, g_b = surf.case_gains(case, gain_db)
            assert g_a == pytest.approx(10 ** (gain_db / 20))  # head aligned with the target
            assert 1.0 <= g_b < g_a


def test_reference_scores_cover_the_c1_points():
    table = surf.reference_scores(ROOT)
    cases = {c["case_id"] for c in frozen_cases()}
    for delay in (0, 96, 192, 768):
        assert {cid for cid, d, only in table if d == delay and not only} == cases
    for delay in (96, 192, 768):
        assert {cid for cid, d, only in table if d == delay and only} == cases


def test_reuse_checks_flag_only_frozen_points():
    rows = [dict(case_id="x", delay=96, gain_db=10.0, leak_db=math.inf, only=False, Q=0.5),
            dict(case_id="x", delay=96, gain_db=14.5, leak_db=math.inf, only=False, Q=0.9),
            dict(case_id="x", delay=96, gain_db=10.0, leak_db=20.0, only=False, Q=0.9)]
    checks = surf.reuse_checks(rows, {("x", 96, False): 0.5})
    assert len(checks) == 1 and checks[0]["ok"]


def test_equivalent_leakage_recovers_a_known_mixture():
    a, b = sources(3, n=4000)
    delay, start, kappa, gain = 9, 40, 10 ** (-12 / 20), 0.8
    noise = np.random.default_rng(4).normal(scale=1e-4, size=a.shape)
    est_a = delayed(gain * (a + kappa * b) + noise, delay)
    est_b = delayed(b + 0.1 * a, delay)
    out = leak.measure(np.stack((est_a, est_b), axis=1), a, b, delay, start)
    assert out["A"]["leak_eq_dB"] == pytest.approx(12.0, abs=0.05)
    assert out["A"]["retention_dB"] == pytest.approx(20 * np.log10(gain), abs=0.01)
    assert out["B"]["leak_eq_dB"] == pytest.approx(20.0, abs=0.05)
    assert not out["A"]["inverted"]


def test_equivalent_leakage_flags_a_swap():
    a, b = sources(5, n=3000)
    swapped = np.stack((delayed(b, 4), delayed(a, 4)), axis=1)
    out = leak.measure(swapped, a, b, 4, 10)
    assert out["A"]["leak_eq_dB"] < -100 and out["B"]["leak_eq_dB"] < -100
