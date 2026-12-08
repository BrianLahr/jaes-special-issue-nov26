"""--mbstoi option: selection travels through the environment and is recorded."""
import argparse

import pytest

from aar_pilot import mbstoi_select


def test_default_is_the_reference(monkeypatch):
    monkeypatch.delenv(mbstoi_select.ENV, raising=False)
    assert mbstoi_select.info() == dict(mbstoi_implementation="reference")
    p = argparse.ArgumentParser()
    mbstoi_select.add_argument(p)
    assert p.parse_args([]).mbstoi == "reference"


def test_fast_is_recorded_with_its_code_hash(monkeypatch):
    monkeypatch.delenv(mbstoi_select.ENV, raising=False)
    info = mbstoi_select.select("fast")
    assert info["mbstoi_implementation"] == "fast" and len(info["fast_mbstoi_sha256"]) == 64
    monkeypatch.delenv(mbstoi_select.ENV, raising=False)


def test_unknown_choice_is_refused(monkeypatch):
    with pytest.raises(ValueError):
        mbstoi_select.select("approx")
    monkeypatch.setenv(mbstoi_select.ENV, "approx")
    with pytest.raises(ValueError):
        mbstoi_select.current()
