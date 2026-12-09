"""diagnostic-012: the gain-law composition at G = 10 dB is the lambda = 1 composition, bit for bit."""
import numpy as np

from aar_pilot import diagnose_gain_real as gain
from aar_pilot import diagnose_lambda_real as lam
from aar_pilot.evaluation import reinforce


def _signals(n=4000, seed=0):
    rng = np.random.default_rng(seed)
    direct = rng.standard_normal((n, 2))
    streams = rng.standard_normal((n, 2, 2))
    gate = rng.random(n) > 0.3
    return direct, streams, gate


def test_g10_equals_lambda1_separators():
    direct, streams, gate = _signals()
    gains = (10 ** 0.5, 1.0517362069155876)
    s = [streams[:, 0], streams[:, 1]]
    assert np.array_equal(gain.compose(direct, s, gains, False), lam.compose(direct, streams, gains, 1.0))
    assert np.array_equal(gain.compose(direct, s, gains, False), reinforce(direct, streams, gains))
    assert np.array_equal(gain.compose(direct, s, gains, False, gate),
                          lam.compose(direct, streams, gains, 1.0, gate))
    assert np.array_equal(gain.compose(direct, s, gains, True),
                          lam.compose(direct, streams, gains, float("inf")))


def test_g10_equals_lambda1_net():
    from aar_pilot.evaluate_tasnet import compose as net_compose
    direct, streams, _ = _signals(seed=1)
    gains = (10 ** 0.5, 1.05)
    assert np.array_equal(gain.compose(direct, [streams[:, 0], None], gains, False),
                          net_compose(direct, streams[:, 0], gains, 1.0))
