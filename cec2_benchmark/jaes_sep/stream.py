"""Causal STFT/WOLA streams. A frame is computed only when its last sample arrives.

The stream returns H samples for every H received. The WOLA overlap itself
places input at offset N-H, but a whole input block is not available until
its END. We explicitly queue one full output block before exposing it. Thus
this array-indexed streaming implementation has conservative total delay D=N.
This guarantees y[n] never depends on x[n+1:] in output-array time indices.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class STFTConfig:
    n_fft: int = 512
    hop: int = 128
    fs: int = 44100

    def __post_init__(self)->None:
        if self.n_fft <= 0 or self.hop <= 0 or self.n_fft % self.hop or self.hop >= self.n_fft:
            raise ValueError('Require N>H>0 and N divisible by H.')
        if self.fs <= 0:
            raise ValueError('fs must be positive')

    @property
    def delay_samples(self)->int:
        """Total delay with an explicit one-hop ready-to-play FIFO."""
        return self.n_fft

    @property
    def internal_wola_delay_samples(self)->int:
        return self.n_fft-self.hop

    @property
    def deadline_ms(self)->float:
        return 1000*self.hop/self.fs

    @property
    def delay_ms(self)->float:
        return 1000*self.delay_samples/self.fs

class CausalAnalysis:
    def __init__(self, channels:int, cfg:STFTConfig):
        self.cfg=cfg
        self.buffer=np.zeros((cfg.n_fft, channels), dtype=np.float64)
        self.win=np.sqrt(np.hanning(cfg.n_fft+1)[:-1])
        self.frames=0

    def push(self, block:np.ndarray)->np.ndarray:
        b=np.asarray(block,dtype=np.float64)
        if b.shape!=(self.cfg.hop,self.buffer.shape[1]):
            raise ValueError(f'expected {(self.cfg.hop,self.buffer.shape[1])}, got {b.shape}')
        h=self.cfg.hop
        self.buffer[:-h]=self.buffer[h:]
        self.buffer[-h:]=b
        self.frames+=1
        return np.fft.rfft(self.buffer*self.win[:,None],axis=0)

class CausalSynthesis:
    def __init__(self, channels:int, cfg:STFTConfig):
        self.cfg=cfg
        self.win=np.sqrt(np.hanning(cfg.n_fft+1)[:-1])
        self.accum=np.zeros((cfg.n_fft,channels), dtype=np.float64)
        self.norm=np.zeros(cfg.n_fft,dtype=np.float64)

    def push(self, frame:np.ndarray)->np.ndarray:
        cfg=self.cfg
        if frame.shape!=(cfg.n_fft//2+1,self.accum.shape[1]):
            raise ValueError('frame dimensions mismatch')
        x=np.fft.irfft(frame,n=cfg.n_fft,axis=0)*self.win[:,None]
        self.accum+=x
        self.norm+=self.win**2
        h=cfg.hop
        y=self.accum[:h].copy() / np.maximum(self.norm[:h,None],1e-12)
        self.accum[:-h]=self.accum[h:]
        self.accum[-h:]=0
        self.norm[:-h]=self.norm[h:]
        self.norm[-h:]=0
        return y

class IdentityStream:
    def __init__(self, channels:int,cfg:STFTConfig):
        self.analysis=CausalAnalysis(channels,cfg)
        self.synthesis=CausalSynthesis(channels,cfg)
        self.pending=np.zeros((cfg.hop,channels),dtype=np.float64)

    def push(self, block:np.ndarray)->np.ndarray:
        produced=self.synthesis.push(self.analysis.push(block))
        ready=self.pending
        self.pending=produced
        return ready

def process_identity(x:np.ndarray,cfg:STFTConfig)->np.ndarray:
    stream=IdentityStream(x.shape[1],cfg)
    n=len(x); padded=np.pad(x,((0,(-n)%cfg.hop),(0,0)))
    return np.vstack([stream.push(b) for b in padded.reshape(-1,cfg.hop,x.shape[1])])[:n]
