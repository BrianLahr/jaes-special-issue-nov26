"""diagnostic-011: scene pool pairing and split guards."""
import pytest

from aar_pilot import run
from aar_pilot.scene_pool import EXTRA_SPEAKERS, choose_file, extra_dyads


def test_extra_dyads_are_disjoint_seeded_and_train_only():
    dyads = extra_dyads(EXTRA_SPEAKERS, 20261208)
    flat = [s for d in dyads for s in d]
    assert len(dyads) == 43 and len(flat) == len(set(flat))
    assert all(a < b for a, b in dyads)
    assert not {"p001", "p002"} & set(flat)
    assert not {f"p{i}" for i in range(90, 108)} & set(flat)
    assert dyads == extra_dyads(EXTRA_SPEAKERS, 20261208)
    assert dyads != extra_dyads(EXTRA_SPEAKERS, 1)


def test_file_choice_is_deterministic_and_needs_six_seconds():
    eligible = [dict(relative_path=f"p010/f{i}.wav", stem=f"f{i}", frames=300000 + i) for i in range(5)]
    assert choose_file(eligible, "p010", 7) == choose_file(list(reversed(eligible)), "p010", 7)
    with pytest.raises(ValueError):
        choose_file([dict(relative_path="x", stem="x", frames=1000)], "p010", 7)


def test_test_split_is_never_allowed():
    assert "test" not in run.ALLOWED_SPLITS and "extra" in run.ALLOWED_SPLITS
