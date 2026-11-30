from pathlib import Path
import numpy as np
import pytest
import soundfile as sf
from jaes_sep.data import candidate_roots,discover,diagnose,load_scene
from jaes_sep.stream import STFTConfig
from jaes_sep.spatial import Calibration,CausalSpatialBank
from jaes_sep.benchmark import _ci,_room_ci


def test_cec2_official_layout_found(tmp_path):
    d=tmp_path/'clarity_CEC2_data'/'clarity_data'/'dev'/'scenes'
    d.mkdir(parents=True)
    fs=8000
    n=fs*5
    a=np.zeros((n,2));a[fs*3:fs*4]=0.05
    b=np.zeros((n,2));b[:]=.012
    for ch in [1,2,3]:
        for kind,x in [('mixed',a+b),('target',a),('interferer',b)]:
            sf.write(d/f'S01234_{kind}_CH{ch}.wav',x,fs,subtype='FLOAT')
    found=discover(tmp_path)
    assert found==[d/'S01234_mixed_CH1.wav']
    assert 'Discovered mixtures: 1' in diagnose(tmp_path)
    s=load_scene(found[0],channels=6)
    assert s.mixture.shape==(n,6)
    np.testing.assert_allclose(s.mixture,s.target+s.interference,atol=1e-7)


def test_single_method_outputs_match_all_methods():
    from scripts.make_synthetic import create
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p=create(Path(td),fs=8000,seconds=5.8)
        x=load_scene(p).mixture
    cfg=STFTConfig(128,32,8000)
    cal=Calibration(noise_end_s=1.5,mix_start_s=2.20,mix_end_s=3.0)
    all_out=CausalSpatialBank(2,cfg,cal).process(x)
    for method in ('das','mvdr','mwf'):
        bank=CausalSpatialBank(2,cfg,cal,methods=(method,))
        out=bank.process(x)
        np.testing.assert_allclose(out[method+'_target'],all_out[method+'_target'],rtol=1e-10,atol=1e-9)
        assert len(bank.active_frame_ms)>0
        assert bank.calibration_build_ms>=0.


def test_scene_and_room_bootstrap():
    s=_ci(np.array([1.,2.,3.,4.]),seed=2026,reps=500)
    assert s['n']==4
    assert s['mean_ci95_lo']<=2.5<=s['mean_ci95_hi']
    rooms=_room_ci(np.array([1.,2.,3.,4.]),np.array(['A','A','B','B']),2026,500)
    assert rooms['n_rooms']==2
    assert rooms['room_ci95_lo']<=2.5<=rooms['room_ci95_hi']


def test_future_perturbation_is_causal_with_single_method():
    cfg=STFTConfig(128,32,8000)
    cal=Calibration(noise_end_s=.2,mix_start_s=.3,mix_end_s=.4)
    rng=np.random.default_rng(1)
    a=rng.standard_normal((8000,6))*0.1
    b=a.copy();b[6000:]*=12
    for method in ('das','mvdr','mwf'):
        ya=CausalSpatialBank(6,cfg,cal,methods=(method,)).process(a)
        yb=CausalSpatialBank(6,cfg,cal,methods=(method,)).process(b)
        np.testing.assert_allclose(ya[method+'_target'][:6000],yb[method+'_target'][:6000],atol=1e-8)


def test_cec2_actual_mix_naming_2_and_6_channels(tmp_path):
    """Regression: official user's S06001_mix_CH1.wav, not _mixed_."""
    d=tmp_path/'clarity_CEC2_data'/'clarity_data'/'dev'/'scenes'
    d.mkdir(parents=True)
    fs=8000
    n=fs*5
    rng=np.random.default_rng(42)
    a=rng.standard_normal((n,2))*0.015
    b=rng.standard_normal((n,2))*0.01
    for ch in (1,2,3):
        for kind,x in [('mix',a+b),('target',a),('interferer',b)]:
            sf.write(d/f'S06001_{kind}_CH{ch}.wav',x,fs,subtype='FLOAT')
    found=discover(tmp_path)
    assert found==[d/'S06001_mix_CH1.wav']
    assert 'Discovered mixtures: 1' in diagnose(tmp_path)
    assert 'OK S06001_mix_CH3.wav' in diagnose(tmp_path)
    for channels in (2,6):
        scene=load_scene(found[0],channels=channels)
        assert scene.mixture.shape==(n,channels)
        assert scene.paths['mixed_CH1'].endswith('_mix_CH1.wav')
        np.testing.assert_allclose(scene.mixture,scene.target+scene.interference,atol=1e-7)


def test_prefer_mix_over_mixed_when_both_names_exist(tmp_path):
    d=tmp_path/'clarity_CEC2_data'/'clarity_data'/'dev'/'scenes'
    d.mkdir(parents=True)
    (d/'S06001_mixed_CH1.wav').touch()
    (d/'S06001_mix_CH1.wav').touch()
    assert discover(tmp_path)==[d/'S06001_mix_CH1.wav']
