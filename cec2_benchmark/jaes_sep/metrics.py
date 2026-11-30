"""Aligned objective metrics. These are engineering proxies, not listening tests."""
from __future__ import annotations
import numpy as np
from scipy.signal import stft, correlate

EPS=1e-12

def si_sdr(ref:np.ndarray,est:np.ndarray)->float:
    r=np.asarray(ref,dtype=float).flatten();e=np.asarray(est,dtype=float).flatten()
    if np.mean(r*r)<EPS:return float('nan')
    r=r-r.mean();e=e-e.mean()
    alpha=np.dot(e,r)/(np.dot(r,r)+EPS)
    proj=alpha*r
    noise=e-proj
    return float(10*np.log10((np.dot(proj,proj)+EPS)/(np.dot(noise,noise)+EPS)))

def snr(ref:np.ndarray,est:np.ndarray)->float:
    return float(10*np.log10((np.sum(ref**2)+EPS)/(np.sum((ref-est)**2)+EPS)))

def stoi_score(ref:np.ndarray,est:np.ndarray,fs:int,extended:bool=False)->float:
    try:
        from pystoi import stoi
        if len(ref)<fs*.5 or np.max(np.abs(ref))<1e-9:return float('nan')
        return float(stoi(ref,est,fs,extended=extended))
    except ImportError:return float('nan')

def ild_ipd_errors(ref:np.ndarray,est:np.ndarray,fs:int,n_fft:int=512,hop:int=128)->dict[str,float]:
    # Explicitly for the *stereo target estimates*; interference contamination
    # and spatial distortion both contribute to these deviations.
    from scipy.signal import stft as spstft
    spec=[]
    for a in (ref,est):
        chans=[]
        for c in (0,1):
            _,_,z=spstft(a[:,c],fs=fs,nperseg=n_fft,noverlap=n_fft-hop,boundary=None,padded=False)
            chans.append(z)
        spec.append(np.stack(chans,axis=-1))
    R,E=spec
    energy=np.sum(np.abs(R)**2,axis=-1)
    keep=energy>max(np.max(energy)*1e-4,1e-16)
    if not np.any(keep):return {'ild_rmse_db':float('nan'),'ipd_rmse_deg':float('nan')}
    # Fraction of bins close to spectral nulls excluded via reference magnitude gate
    ild=lambda z:20*np.log10((np.abs(z[...,0])+1e-10)/(np.abs(z[...,1])+1e-10))
    phase=lambda z:np.angle(z[...,0]*z[...,1].conj())
    w=energy[keep];w=w/w.sum()
    e_l=ild(E)-ild(R)
    e_p=np.angle(np.exp(1j*(phase(E)-phase(R))))
    return {'ild_rmse_db':float(np.sqrt(np.sum(w*e_l[keep]**2))),
            'ipd_rmse_deg':float(np.rad2deg(np.sqrt(np.sum(w*e_p[keep]**2))))}

def block_stats(ms:list[float],cfg)->dict[str,float]:
    v=np.asarray(ms)
    return {'rtf':float(v.sum()/1000/(len(v)*cfg.hop/cfg.fs)),
            'block_p50_ms':float(np.percentile(v,50)),
            'block_p95_ms':float(np.percentile(v,95)),
            'block_p99_ms':float(np.percentile(v,99)),
            'block_max_ms':float(np.max(v)),
            'overrun_pct':float(100*np.mean(v>cfg.deadline_ms)),
            'hop_deadline_ms':cfg.deadline_ms,'algorithm_delay_ms':cfg.delay_ms}
