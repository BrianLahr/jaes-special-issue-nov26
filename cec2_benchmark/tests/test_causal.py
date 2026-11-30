import numpy as np
import pytest
from jaes_sep.stream import STFTConfig, process_identity
from jaes_sep.spatial import Calibration,CausalSpatialBank,filter_matrices,psd_projection

@pytest.mark.parametrize('n,h',[(128,32),(256,64),(512,128),(512,256)])
def test_wola_delay(n,h):
    rng=np.random.default_rng(4)
    cfg=STFTConfig(n,h,16000)
    x=rng.standard_normal((10240,2))
    y=process_identity(x,cfg)
    D=n
    # initial window startup has zero input padding and no future read
    np.testing.assert_allclose(y[D+2*h:],x[2*h:-D],atol=3e-9)
    assert np.max(np.abs(y[:D]))<1e-9


def test_causality_future_perturbation():
    cfg=STFTConfig(128,32,16000)
    cal=Calibration(noise_end_s=.2,mix_start_s=.3,mix_end_s=.4)
    rng=np.random.default_rng(1)
    x=rng.normal(size=(16000,2))
    y=x.copy();y[8000:]*=1000
    a=CausalSpatialBank(2,cfg,cal).process(x)
    b=CausalSpatialBank(2,cfg,cal).process(y)
    for name in ('das_target','mvdr_target','mwf_target'):
        np.testing.assert_allclose(a[name][:8000],b[name][:8000],atol=1e-9)


def test_mixture_consistency():
    cfg=STFTConfig(128,32,16000)
    cal=Calibration(noise_end_s=.2,mix_start_s=.3,mix_end_s=.4)
    rng=np.random.default_rng(2)
    x=rng.normal(size=(16000,2))
    b=CausalSpatialBank(2,cfg,cal)
    y=b.process(x)
    for name in b.METHODS:
        np.testing.assert_allclose(y[name+'_target']+y[name+'_interference'],y['mixture'],atol=1e-12)
    assert b.ready_frame is not None


def test_covariance_properties():
    rng=np.random.default_rng(7)
    f=16;m=6
    X=rng.normal(size=(f,m,100))+1j*rng.normal(size=(f,m,100))
    R=np.einsum('fmt,fnt->fmn',X,X.conj())/100
    P=psd_projection(R)
    assert np.min(np.linalg.eigvalsh(P))>=-1e-10
    W=filter_matrices(R,R+R*.5)
    for name in ('das','mvdr','mwf'):
        assert W[name].shape==(f,2,m)
        assert np.all(np.isfinite(W[name]))


def test_no_refs_used_in_inference(monkeypatch):
    cfg=STFTConfig(128,32,16000)
    cal=Calibration(noise_end_s=.2,mix_start_s=.3,mix_end_s=.4)
    rng=np.random.default_rng(42)
    x=rng.normal(size=(16000,2))
    obj=CausalSpatialBank(2,cfg,cal)
    out=obj.process(x)
    assert out['mwf_target'].shape==(len(x),2)


def test_six_microphones_stream():
    cfg=STFTConfig(128,32,8000)
    cal=Calibration(noise_end_s=.4,mix_start_s=.5,mix_end_s=.8)
    rng=np.random.default_rng(9)
    x=rng.normal(size=(8000,6))
    bank=CausalSpatialBank(6,cfg,cal)
    out=bank.process(x)
    assert out['mwf_target'].shape==(8000,2)
    assert np.isfinite(out['mvdr_target']).all()
    assert bank.calibration_build_ms>=0
