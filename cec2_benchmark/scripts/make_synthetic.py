"""Create a local self-contained example with true separate sources.

It is an ENGINEERING SMOKE TEST, not a CEC2 scientific result.
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

def create(root:Path=Path('data_synthetic'),fs:int=16000,seconds:float=6.4,seed:int=10):
    root.mkdir(parents=True,exist_ok=True)
    N=int(fs*seconds); t=np.arange(N)/fs
    r=np.random.default_rng(seed)
    # Independent noise-filtered harmonic streams, with gradually varying envelope
    s1=(np.sin(2*np.pi*210*t)+.7*np.sin(2*np.pi*430*t)+.4*np.sin(2*np.pi*770*t))
    s1+=.2*sosfilt(butter(4,[250,2600],btype='bandpass',fs=fs,output='sos'),r.normal(size=N))
    s1*=np.maximum(0,np.sin(2*np.pi*.75*t))*.09
    s1[:int(2*fs)]=0
    s2=.6*np.sin(2*np.pi*350*t)+.6*np.sin(2*np.pi*690*t)+.4*r.normal(size=N)
    s2=sosfilt(butter(4,2400,fs=fs,output='sos'),s2)
    s2*=.055*(.4+.6*np.maximum(0,np.cos(2*np.pi*.6*t)))
    # Two microphones: sources have different direct-path time/level cues
    def shift(a,k):
        return np.pad(a,(k,0))[:len(a)]
    A=np.stack([s1, .72*shift(s1,4)],axis=1)
    B=np.stack([.73*shift(s2,5),s2],axis=1)
    M=A+B
    assert np.max(np.abs(M))<1.0
    scene='S99999'
    for key,a in [('mixed',M),('target',A),('interferer',B)]:
        sf.write(root/f'{scene}_{key}_CH1.wav',a,fs,subtype='FLOAT')
    return root/f'{scene}_mixed_CH1.wav'

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=Path('data_synthetic'))
    args=p.parse_args()
    print(create(args.out))
