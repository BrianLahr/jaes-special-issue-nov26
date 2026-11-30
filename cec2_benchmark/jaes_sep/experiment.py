"""Run causal algorithms, score separated components, write listening examples."""
from __future__ import annotations
import csv,json
from pathlib import Path
import numpy as np
import soundfile as sf
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from .data import Scene
from .stream import STFTConfig,CausalAnalysis,CausalSynthesis
from .spatial import CausalSpatialBank, Calibration
from .metrics import si_sdr,snr,stoi_score,ild_ipd_errors,block_stats


def frozen_component(x:np.ndarray,W:np.ndarray,cfg:STFTConfig)->np.ndarray:
    """For diagnostics only: apply frozen filter to known clean component.
    This reads a reference *after* inference, never to design a filter.
    """
    ana=CausalAnalysis(x.shape[1],cfg)
    syn=CausalSynthesis(2,cfg)
    h=cfg.hop;n=len(x)
    blocks=np.pad(x,((0,(-n)%h),(0,0))).reshape(-1,h,x.shape[1])
    prev=np.zeros((h,2))
    outputs=[]
    for b in blocks:
        produced=syn.push(np.einsum('fcm,fm->fc',W,ana.push(b),optimize=True))
        outputs.append(prev)
        prev=produced
    return np.vstack(outputs)[:n]


def audit_mix(scene:Scene, cal:Calibration)->dict:
    err=scene.mixture-(scene.target+scene.interference)
    def rms(x):return float(np.sqrt(np.mean(x*x)+1e-24))
    noise_slice=slice(int(cal.noise_start_s*scene.fs),int(cal.noise_end_s*scene.fs))
    mix_slice=slice(int(cal.mix_start_s*scene.fs),int(cal.mix_end_s*scene.fs))
    r_t=rms(scene.target[noise_slice]);r_n=rms(scene.interference[noise_slice])
    r_tm=rms(scene.target[mix_slice]);r_global=rms(scene.target)
    ratio=20*np.log10((r_t+1e-12)/(r_n+1e-12))
    valid_prefix=(ratio<=-20.0 and r_n>1e-7)
    valid_mix=r_tm>=.1*r_global and r_global>1e-7
    return {'mix_nrmse':float(np.linalg.norm(err)/(np.linalg.norm(scene.mixture)+1e-12)),
            'target_rms_prefix':r_t, 'interferer_rms_prefix':r_n,
            'prefix_target_to_interference_db':float(ratio),
            'mix_calibration_target_rms':r_tm,'global_target_rms':r_global,
            'cal_noise_prefix_valid':bool(valid_prefix),
            'cal_target_active_in_mix_window':bool(valid_mix),
            'calibration_audit_pass':bool(valid_prefix and valid_mix)}


def evaluate(scene:Scene,cfg:STFTConfig,cal:Calibration,
             output:Path|None=None,save_audio:bool=True,make_figures:bool=True,
             methods:tuple[str,...]=('das','mvdr','mwf'),
             min_score_s:float=1.0):
    if not np.isfinite(min_score_s) or min_score_s<0.5:
        raise ValueError('min_score_s must be finite and >= 0.5 s for STOI/ESTOI and robust scoring')
    if scene.fs!=cfg.fs:raise ValueError(f'fs mismatch {scene.fs} != {cfg.fs}')
    bank=CausalSpatialBank(scene.mixture.shape[1],cfg,cal,methods=methods)
    signals=bank.process(scene.mixture)
    assert bank.filter is not None
    # Exclude calibration period and WOLA transient by at least 2 hops.
    begin=int(np.ceil((cal.mix_end_s+cfg.delay_ms/1000+.05)*scene.fs))
    end=len(scene.mixture)
    D=cfg.delay_samples
    # x_out[n] is physical output for x_in[n-D]. Align score to shifted truth.
    available=(end-begin)/scene.fs
    if available < min_score_s:
        raise ValueError(f'Scene retains only {available:.3f} s after calibration; required >= {min_score_s:.3f} s (scene duration {end/scene.fs:.3f} s, evaluation starts {begin/scene.fs:.3f} s)')
    xA=scene.target; xB=scene.interference
    truth_A=xA[begin-D:end-D,:2]
    truth_B=xB[begin-D:end-D,:2]
    truth_mix=scene.mixture[begin-D:end-D,:2]
    metrics=[]
    for meth in bank.METHODS:
        target=signals[meth+'_target'][begin:end]
        interference=signals[meth+'_interference'][begin:end]
        referenceA=truth_A
        # target-to-interference ratio of the target estimate (diagnostic):
        Aproc=frozen_component(xA,bank.filter[meth],cfg)[begin:end]
        Bproc=frozen_component(xB,bank.filter[meth],cfg)[begin:end]
        sinr=10*np.log10((np.sum(Aproc**2)+1e-12)/(np.sum(Bproc**2)+1e-12))
        clean_sir=10*np.log10((np.sum(referenceA**2)+1e-12)/(np.sum(truth_B**2)+1e-12))
        rows={
            'scene':scene.scene_id,'method':meth,'microphones':scene.mixture.shape[1],
            'score_start_s':begin/scene.fs,'score_duration_s':(end-begin)/scene.fs,
            'min_required_score_s':float(min_score_s),
            'si_sdr_mean_db':float(np.nanmean([si_sdr(referenceA[:,e],target[:,e]) for e in range(2)])),
            'si_sdr_improvement_db':float(np.nanmean([si_sdr(referenceA[:,e],target[:,e])-si_sdr(referenceA[:,e],truth_mix[:,e]) for e in range(2)])),
            'snr_mean_db':float(np.mean([snr(referenceA[:,e],target[:,e]) for e in range(2)])),
            'si_sdr_interference_mean_db':float(np.nanmean([si_sdr(truth_B[:,e],interference[:,e]) for e in range(2)])),
            'snr_interference_mean_db':float(np.mean([snr(truth_B[:,e],interference[:,e]) for e in range(2)])),
            'sir_input_db':float(clean_sir),'sir_estimate_db':float(sinr),
            'sir_improvement_db':float(sinr-clean_sir),
            'target_component_snr_db':snr(referenceA,Aproc),
            'reference_decomposition_error':float(np.linalg.norm(target-(Aproc+Bproc))/(np.linalg.norm(target)+1e-12)),
            'stoi_mean':float(np.nanmean([stoi_score(referenceA[:,e],target[:,e],cfg.fs) for e in range(2)])),
            'estoi_mean':float(np.nanmean([stoi_score(referenceA[:,e],target[:,e],cfg.fs,True) for e in range(2)])),
            **ild_ipd_errors(referenceA,target,cfg.fs,cfg.n_fft,cfg.hop),
        }
        metrics.append(rows)
    active_stats=block_stats(bank.active_frame_ms,cfg) if bank.active_frame_ms else {}
    metadata={**audit_mix(scene,cal),**block_stats(bank.frame_ms,cfg),
              **{'active_'+k:v for k,v in active_stats.items()},
              'calibration_ready_s':(bank.ready_frame or 0)*cfg.hop/cfg.fs,
              'noise_frames':bank.n_noise,'mixed_frames':bank.n_mix,
              'calibration_build_ms_outside_callback':bank.calibration_build_ms,
              'rtf_including_calibration_setup':float((sum(bank.frame_ms)+bank.calibration_build_ms)/1000/(len(bank.frame_ms)*cfg.hop/cfg.fs)),
              'causal':True, 'calibration':'mixture-only known interference-only prefix; no target references',
              'no_embedded_execution_claim':True,'min_score_s':float(min_score_s),
              'score_duration_s':float(available),'method_names':list(bank.METHODS),
              'file_paths':scene.paths}
    if output:
        output.mkdir(parents=True,exist_ok=True)
        with open(output/'metrics.csv','w',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,metrics[0].keys());writer.writeheader();writer.writerows(metrics)
        (output/'manifest.json').write_text(json.dumps({'fs':scene.fs,'n_fft':cfg.n_fft,'hop':cfg.hop,
               'delay_samples':D,'calibration':cal.__dict__,'diagnostics':metadata},indent=2,ensure_ascii=False),encoding='utf-8')
        if save_audio:
            # All WAVs share ONE gain. No per-method normalization masking errors.
            peak=max(float(np.max(np.abs(a))) for a in [truth_A,truth_B,truth_mix]+[signals[k][begin:end] for k in signals])
            gain=min(1.0,0.95/max(peak,1e-8))
            clips={'reference_target':truth_A,'reference_interference':truth_B,'mixture':truth_mix}
            clips.update({k:signals[k][begin:end] for k in signals if k!='mixture'})
            for label,a in clips.items():
                sf.write(output/(label+'.wav'),(a*gain).astype(np.float32),scene.fs,subtype='PCM_24')
            (output/'audio_gain.txt').write_text(f'All files multiplied by common gain {gain:.12f}.\nSamples aligned for listening (original fixed latency excluded).\n',encoding='utf-8')
        if make_figures and set(bank.METHODS)=={'das','mvdr','mwf'}:
            plot_comparison(truth_A,truth_B,truth_mix,signals,begin,end,scene.fs,output,metrics)
    return {'scores':metrics,'diagnostics':metadata,'signals':signals,'bank':bank}


def plot_comparison(target,interf,mix,signals,begin,end,fs,out,rows):
    # Fixed scale across waveforms and spectra, same evaluation time interval.
    fig,ax=plt.subplots(4,2,figsize=(13,9),sharex=True)
    max_s=min(len(mix),int(3*fs));t=np.arange(max_s)/fs
    series=[('Target reference (A)',target),('Interference reference (B)',interf),
            ('DS target A',signals['das_target'][begin:end]),('DS interference B',signals['das_interference'][begin:end]),
            ('MVDR target A',signals['mvdr_target'][begin:end]),('MVDR interference B',signals['mvdr_interference'][begin:end]),
            ('MWF target A',signals['mwf_target'][begin:end]),('MWF interference B',signals['mwf_interference'][begin:end])]
    lim=max(np.max(np.abs(v[:max_s])) for _,v in series)*1.05+1e-9
    for a,(title,v) in zip(ax.flat,series):
        a.plot(t,v[:max_s,0],lw=.55)
        a.set(title=title,ylim=(-lim,lim));a.grid(alpha=.15)
    for a in ax[-1,:]:a.set_xlabel('Time since evaluation start (s)')
    fig.suptitle('Same amplitude scale; left microphone; calibrated period excluded')
    fig.tight_layout();fig.savefig(out/'waveforms.png',dpi=130);plt.close(fig)
    from scipy.signal import stft
    fig,ax=plt.subplots(4,2,figsize=(13,10),sharex=True,sharey=True)
    zlist=[]
    for _,v in series:
        freq,ti,z=stft(v[:max_s,0],fs,nperseg=512,noverlap=384,boundary=None)
        zlist.append(z)
    maxdb=20*np.log10(max(np.max(np.abs(z)) for z in zlist)+1e-12)
    for a,(title,_),z in zip(ax.flat,series,zlist):
        a.pcolormesh(ti,freq,20*np.log10(np.abs(z)+1e-9),vmin=maxdb-75,vmax=maxdb,shading='auto',cmap='magma',rasterized=True)
        a.set(title=title,ylim=(0,8000))
    for a in ax[-1,:]:a.set_xlabel('Time since evaluation start (s)')
    fig.suptitle('Same STFT level scale; left microphone')
    fig.tight_layout();fig.savefig(out/'spectrograms.png',dpi=130);plt.close(fig)
