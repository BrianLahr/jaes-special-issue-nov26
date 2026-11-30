"""Regression: CEC2 scenes can end before 5.36 s despite valid calibration."""
from pathlib import Path
import numpy as np
import pytest
from scripts.make_synthetic import create
from jaes_sep.data import load_scene
from jaes_sep.stream import STFTConfig
from jaes_sep.spatial import Calibration
from jaes_sep.experiment import evaluate


def test_short_scene_passes_explicit_one_second_scoring_window(tmp_path: Path) -> None:
    p = create(tmp_path / 'data', fs=8000, seconds=4.9)
    scene = load_scene(p)
    cfg = STFTConfig(128, 32, scene.fs)
    out = evaluate(scene, cfg, Calibration(), output=None,
                   save_audio=False, make_figures=False, methods=('das',),
                   min_score_s=1.0)
    assert len(out['scores']) == 1
    assert 1.0 <= out['scores'][0]['score_duration_s'] < 2.0
    assert out['diagnostics']['calibration_audit_pass'] is True
    assert out['scores'][0]['min_required_score_s'] == 1.0
    with pytest.raises(ValueError, match='retains only'):
        evaluate(scene, cfg, Calibration(), output=None,
                 save_audio=False, make_figures=False, methods=('das',),
                 min_score_s=2.0)
