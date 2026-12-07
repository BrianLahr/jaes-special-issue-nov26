"""diagnostic-009: wrong look-direction template for source A."""
import numpy as np
import pytest

from aar_pilot.separator import wrong_template_direction

GRID = {float(az): None for az in range(-180, 180, 2)}


def test_zero_offset_is_the_frozen_direction():
    for b in (-120.0, -20.0, 60.0):
        assert wrong_template_direction(0.0, b, 0.0, GRID) == 0.0


@pytest.mark.parametrize("b,offset,expected", [(20.0, 4.0, 4.0), (-20.0, 4.0, -4.0),
                                               (60.0, 10.0, 10.0), (-120.0, 10.0, -10.0),
                                               (120.0, 10.0, 10.0)])
def test_offset_moves_towards_b(b, offset, expected):
    assert wrong_template_direction(0.0, b, offset, GRID) == expected


def test_offset_must_exist_on_the_measured_grid():
    with pytest.raises(ValueError):
        wrong_template_direction(0.0, 20.0, 5.0, GRID)  # KEMAR grid is 2 degrees
    with pytest.raises(ValueError):
        wrong_template_direction(0.0, 20.0, -4.0, GRID)


def test_wraps_across_180():
    assert wrong_template_direction(178.0, -170.0, 4.0, GRID) == -178.0
