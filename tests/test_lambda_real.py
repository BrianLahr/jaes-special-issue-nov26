import numpy as np
import pytest

from aar_pilot import diagnose_lambda_real as lam
from aar_pilot import diagnostics as diag
from aar_pilot.evaluation import delayed, reinforce

GAINS = (3.1622776601683795, 1.0517362069155876)


def scene(seed=3, n=400, delay=7):
    rng = np.random.default_rng(seed)
    a, b = rng.normal(scale=0.02, size=(2, n, 2))
    direct = a + b
    clean = np.stack((a, b), axis=1)
    estimates = {"MASK": rng.normal(scale=0.02, size=(n, 2, 2)),
                 "AUXIVA": rng.normal(scale=0.02, size=(n, 2, 2))}
    gate = np.zeros(n, dtype=bool)
    gate[n // 3:] = True
    return dict(a=a, b=b, direct=direct, clean=clean, estimates=estimates, gate=gate,
                delay=delay, gains=GAINS)


def test_unit_scale_reproduces_official_compositions_bit_for_bit():
    d = scene()
    np.testing.assert_array_equal(lam.condition_waveform(d, "ORACLE0", 1.0),
                                  reinforce(d["direct"], d["clean"], GAINS))
    np.testing.assert_array_equal(lam.condition_waveform(d, "ORACLE_D", 1.0),
                                  reinforce(d["direct"], delayed(d["clean"], d["delay"]), GAINS))
    for method in lam.METHODS:
        np.testing.assert_array_equal(lam.condition_waveform(d, method, 1.0),
                                      reinforce(d["direct"], d["estimates"][method], GAINS))
    np.testing.assert_array_equal(
        lam.condition_waveform(d, "ORACLE_D_GATED", 1.0),
        diag.gated_oracle(d["direct"], d["a"], d["b"], GAINS, d["delay"], d["gate"]))


def test_scale_is_linear_in_the_reinforcement_and_zero_is_direct():
    d = scene()
    one = lam.condition_waveform(d, "AUXIVA", 1.0) - d["direct"]
    for scale in lam.LAMBDAS:
        y = lam.condition_waveform(d, "AUXIVA", scale)
        np.testing.assert_allclose(y - d["direct"], scale * one, rtol=0, atol=1e-15)
    np.testing.assert_array_equal(lam.compose(d["direct"], d["estimates"]["MASK"], GAINS, 0.0),
                                  d["direct"])


def test_infinite_scale_is_reinforcement_only():
    d = scene()
    only = lam.condition_waveform(d, "MASK", float("inf"))
    np.testing.assert_allclose(only, reinforce(d["direct"], d["estimates"]["MASK"], GAINS)
                               - d["direct"], rtol=0, atol=1e-15)


def test_gate_zeroes_reinforcement_outside_active_samples():
    d = scene()
    y = lam.condition_waveform(d, "ORACLE_D_GATED", 2.0)
    np.testing.assert_array_equal(y[~d["gate"]], d["direct"][~d["gate"]])
    full = lam.condition_waveform(d, "ORACLE_D", 2.0)
    np.testing.assert_array_equal(y[d["gate"]], full[d["gate"]])


def test_compose_rejects_bad_inputs():
    d = scene()
    with pytest.raises(ValueError):
        lam.compose(d["direct"], d["estimates"]["MASK"], GAINS, -1.0)
    with pytest.raises(ValueError):
        lam.compose(d["direct"], d["estimates"]["MASK"], GAINS, 1.0, gate=d["gate"][:-1])
    with pytest.raises(ValueError):
        lam.condition_waveform(d, "OTHER", 1.0)


def test_plan_counts_and_level_control():
    cases = [f"c{i}" for i in range(18)] + list(lam.LEVEL_CASES)
    base = lam.plan(cases[:18], with_oracle0=False, with_level=False)
    assert len(base) == 18 * (4 * len(lam.LAMBDAS) + 3)
    full = lam.plan(cases, with_oracle0=True, with_level=True)
    per_case = 5 * len(lam.LAMBDAS) + 3
    assert len(full) == 21 * per_case + 3 * len(lam.LEVEL_FACTORS)
    level = [it for it in full if it["factor"] != 1.0]
    assert {it["case_id"] for it in level} == set(lam.LEVEL_CASES)
    assert all(it["condition"] == "AUXIVA" and it["scale"] == lam.LEVEL_LAMBDA for it in level)


def test_reuse_checks_flag_any_mismatch_and_ignore_other_scales():
    records = {"x": {"scores": {"ORACLE_D_192": 0.5, "MASK": 0.4, "AUXIVA": 0.45, "ORACLE0": 0.9}}}
    rows = [dict(case_id="x", condition="ORACLE_D", scale=1.0, factor=1.0, Q=0.5),
            dict(case_id="x", condition="MASK", scale=1.0, factor=1.0, Q=0.4 + 1e-9),
            dict(case_id="x", condition="AUXIVA", scale=2.0, factor=1.0, Q=0.0),
            dict(case_id="x", condition="ORACLE0", scale=1.0, factor=1.0, Q=0.9),
            dict(case_id="x", condition="ORACLE_D_GATED", scale=1.0, factor=1.0, Q=0.6)]
    checks = lam.reuse_checks(rows, records, 192, {"x": 0.6})
    assert [c["condition"] for c in checks] == ["ORACLE_D", "MASK", "ORACLE0", "ORACLE_D_GATED"]
    assert [c["ok"] for c in checks] == [True, False, True, True]
    assert len(lam.reuse_checks(rows, records, 192, None)) == 3
