"""Spatial-statistics calibration from observed mixture, then fixed causal
2-output filters: phase-aligned DAS, loaded MVDR, and binaural MWF.

No clean references are consulted here. The calibration schedule ASSUMES an
interference-only prefix, followed by target+interference frames. The prefix
assumption is suited to some CEC2 scenes, not arbitrary recordings.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from .stream import STFTConfig, CausalAnalysis, CausalSynthesis


def make_hermitian(a:np.ndarray)->np.ndarray:
    return 0.5*(a+np.swapaxes(a.conj(),-1,-2))

def psd_projection(a:np.ndarray)->np.ndarray:
    a=make_hermitian(a)
    vals,vecs=np.linalg.eigh(a)
    return (vecs*np.maximum(vals,0)[...,None,:])@np.swapaxes(vecs.conj(),-1,-2)

def filter_matrices(noise:np.ndarray, mixture:np.ndarray,
                    loading:float=.05, speech_weight:float=1.0,
                    methods:tuple[str,...]=("das","mvdr","mwf"))->dict[str,np.ndarray]:
    """Return F x (2 x M) filter matrices, so output = G @ X.

    d is the dominant eigenvector of PSD-projected (R_mix-R_noise),
    converted to a relative transfer vector with d[0]=1 where stable.
    MWF uses the full target covariance; DAS/MVDR assume rank-one target.
    """
    if not methods or not set(methods).issubset({'das','mvdr','mwf'}):
        raise ValueError(f'Invalid methods: {methods}')
    if not (0 < loading <= 1):
        raise ValueError('loading must be in (0,1]')
    if noise.shape != mixture.shape or noise.ndim!=3:
        raise ValueError('covariance shape mismatch')
    f,m,_=noise.shape
    eye=np.eye(m,dtype=np.complex128)
    Rn=psd_projection(noise)
    Rt=psd_projection(mixture-noise)
    trace_n=np.real(np.trace(Rn,axis1=-2,axis2=-1))/m
    trace_t=np.real(np.trace(Rt,axis1=-2,axis2=-1))/m
    # Frequency-specific loading proportional to noise power and global floor.
    global_scale=max(float(np.median(trace_n+trace_t)),1e-10)
    lam=loading*(trace_n+trace_t+global_scale*0.01)
    Rreg=Rn+lam[:,None,None]*eye[None,:,:]
    Rtreg=Rt+Rreg

    vals,vecs=np.linalg.eigh(Rt)
    principal=vecs[:,:,-1]
    denom=principal[:,0]
    bad=np.abs(denom)<.05
    d=principal/(denom[:,None]+(bad*1e-6)[:,None])
    d[bad,:]=0
    d[bad,0]=1
    d=np.clip(np.abs(d),0,10)*np.exp(1j*np.angle(d))
    d[:,0]=1.0
    # Causal bandlimited filters. Reference mic L0, R1, or fallback mono.
    ears=[0,1] if m>=2 else [0,0]
    # Phase-only delay-and-sum: align channels to the estimated RTF phase.
    # A distortionless scalar normalization enforces wᴴd=1 at the reference mic.
    d_phase=np.exp(1j*np.angle(d))
    w0=d_phase/m
    ds_response=np.sum(w0.conj()*d,axis=-1)
    w_das=w0/(np.conj(ds_response)[:,None]+1e-12)
    if 'mvdr' in methods:
        inv_d=np.linalg.solve(Rreg,d[...,None]).squeeze(-1)
        mvdr_den=np.sum(d.conj()*inv_d,axis=-1)
        w_mvdr=inv_d/(mvdr_den[:,None]+1e-12)
    # Each method produces two *images* by back-projecting the filtered mono
    # estimate to reference left/right channels using d_ear.
    out:dict[str,np.ndarray]={}
    for name in methods:
        if name not in ('das','mvdr'):continue
        w = w_das if name=='das' else w_mvdr
        W=np.stack([d[:,e,None]*w.conj() for e in ears],axis=1)
        out[name]=W
    # multichannel Wiener filter estimates reference-channel target images
    if 'mwf' in methods:
        # np.linalg.solve avoids forming the inverse explicitly.
        W=np.linalg.solve(Rt + speech_weight*Rreg, Rt)
        out['mwf']=np.swapaxes(W.conj(),-1,-2)[:,ears,:]
    for name,W in out.items():
        if not np.all(np.isfinite(W)):
            raise RuntimeError('nonfinite filter coefficients: '+name)
    return out

@dataclass(frozen=True)
class Calibration:
    noise_start_s:float=.15
    noise_end_s:float=1.65
    mix_start_s:float=2.20
    mix_end_s:float=3.30
    loading:float=.05
    speech_weight:float=1.0

    def __post_init__(self):
        if not(0<=self.noise_start_s<self.noise_end_s<=self.mix_start_s<self.mix_end_s):
            raise ValueError('invalid chronological calibration schedule')

class CausalSpatialBank:
    """Accept H x M mixture. Emit three targets and complements, each H x 2.

    During calibration, delayed input front pair is passed through unchanged
    as 'target'; this interval is deliberately EXCLUDED from benchmarking.
    Updates only occur AFTER the corresponding samples have arrived.
    """
    METHODS=('das','mvdr','mwf')
    def __init__(self,channels:int,cfg:STFTConfig,cal:Calibration=Calibration(),
                 methods:tuple[str,...]=('das','mvdr','mwf')):
        if channels<2: raise ValueError('at least 2 microphones required')
        if not methods or not set(methods).issubset(set(self.METHODS)):
            raise ValueError('Invalid method subset')
        self.METHODS=tuple(methods)
        self.cfg,self.cal,self.channels=cfg,cal,channels
        self.analysis=CausalAnalysis(channels,cfg)
        self.synth={k:CausalSynthesis(2,cfg) for k in self.METHODS}
        self.total=CausalSynthesis(2,cfg)
        self.n_frames=0
        self.noise=np.zeros((cfg.n_fft//2+1,channels,channels),dtype=np.complex128)
        self.mix=np.zeros_like(self.noise)
        self.n_noise=0; self.n_mix=0
        self.filter:dict[str,np.ndarray]|None=None
        self.ready_frame:int|None=None
        self.ready_to_prepare=False
        self.calibration_build_ms=0.0
        self.frame_ms:list[float]=[]
        self.active_frame_ms:list[float]=[]
        # Expose the PREVIOUS produced block. The current block is only
        # computed when its last input sample arrives; without this FIFO
        # y[t] could depend on input x[t+1:t+H] in array-clock coordinates.
        self.pending={k:np.zeros((cfg.hop,2)) for k in
                      ("mixture",)+tuple(a+b for a in self.METHODS for b in ("_target","_interference"))}

    def _cov(self, X:np.ndarray)->np.ndarray:
        return np.einsum('fm,fn->fmn',X,X.conj(),optimize=True)

    def push(self, block:np.ndarray)->dict[str,np.ndarray]:
        from time import perf_counter
        t0=perf_counter()
        cfg=self.cfg
        X=self.analysis.push(block)
        self.n_frames+=1
        # Time at END of frame, not at frame center, to ensure causal schedule.
        t=self.n_frames*cfg.hop/cfg.fs
        if self.cal.noise_start_s<=t<self.cal.noise_end_s:
            self.noise+=self._cov(X);self.n_noise+=1
        if self.cal.mix_start_s<=t<self.cal.mix_end_s:
            self.mix+=self._cov(X);self.n_mix+=1
        if t>=self.cal.mix_end_s and self.filter is None:
            self.ready_to_prepare=True
        # Reference input (mixture) must use same synthesis and delay as estimates.
        Xfront=X[:,[0,1]]
        full=self.total.push(Xfront)
        out={'mixture':full}
        for name in self.METHODS:
            Y=Xfront if self.filter is None else np.einsum('fcm,fm->fc',self.filter[name],X,optimize=True)
            target=self.synth[name].push(Y)
            out[name+'_target']=target
            # Complement guarantees that the two time-domain objects sum to the
            # delayed microphone mixture even when filter calibration imperfect.
            out[name+'_interference']=full-target
        # Explicit output FIFO enforces sample-indexed non-anticipativity.
        ready=self.pending
        self.pending=out
        elapsed=(perf_counter()-t0)*1000
        self.frame_ms.append(elapsed)
        if self.filter is not None:
            self.active_frame_ms.append(elapsed)
        return ready

    def finalize_calibration(self)->None:
        """Compute frozen coefficients OUTSIDE the deadline-critical audio callback.

        A hosting real-time application can perform this in a non-audio thread,
        then swap the result at a block boundary. Here process() does it
        sequentially between push() calls and separately reports CPU time.
        """
        from time import perf_counter
        if self.filter is not None:return
        if not self.ready_to_prepare:
            raise RuntimeError('not enough data for calibration')
        if self.n_noise<4 or self.n_mix<4:
            raise RuntimeError('not enough calibration frames')
        t0=perf_counter()
        filters=filter_matrices(self.noise/self.n_noise,self.mix/self.n_mix,
                               self.cal.loading,self.cal.speech_weight,self.METHODS)
        self.calibration_build_ms=(perf_counter()-t0)*1000
        self.filter=filters
        self.ready_frame=self.n_frames

    def process(self, x:np.ndarray)->dict[str,np.ndarray]:
        x=np.asarray(x,dtype=np.float64)
        if x.ndim!=2 or x.shape[1]!=self.channels:
            raise ValueError('expected (samples, channels)')
        n=len(x);h=self.cfg.hop
        padded=np.pad(x,((0,(-n)%h),(0,0)))
        chunks=[]
        for b in padded.reshape(-1,h,self.channels):
            chunks.append(self.push(b))
            if self.ready_to_prepare and self.filter is None:
                self.finalize_calibration()  # outside push(), after callback completion
        return {k:np.concatenate([d[k] for d in chunks],axis=0)[:n] for k in chunks[0]}
