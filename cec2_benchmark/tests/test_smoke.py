from pathlib import Path
import numpy as np
from jaes_sep.data import load_scene,discover
from jaes_sep.stream import STFTConfig
from jaes_sep.spatial import Calibration
from jaes_sep.experiment import evaluate
from scripts.make_synthetic import create


def test_full_synthetic_scene_no_references_in_calibration(tmp_path:Path):
    file=create(tmp_path/'scene',fs=8000,seconds=5.8)
    scene=load_scene(file,channels=2,seconds=5.8)
    assert len(discover(tmp_path/'scene'))==1
    cfg=STFTConfig(128,32,8000)
    cal=Calibration(noise_end_s=1.5,mix_start_s=2.20,mix_end_s=3.0)
    x=evaluate(scene,cfg,cal,output=None,save_audio=False,make_figures=False)
    assert len(x['scores'])==3
    assert all(np.isfinite(r['si_sdr_mean_db']) for r in x['scores'])
    assert x['diagnostics']['prefix_target_to_interference_db'] < -100
    for meth in ('das','mvdr','mwf'):
        assert np.allclose(x['signals'][meth+'_target']+x['signals'][meth+'_interference'],
                           x['signals']['mixture'])
    # Synthetic directional scene is designed such that MVDR and MWF should
    # outperform the unprocessed binaural reference for this particular seed.
    scores={r['method']:r['si_sdr_improvement_db'] for r in x['scores']}
    assert scores['mvdr']>0
    assert scores['mwf']>0
