"""Reproducible, paired, scene-level CEC2 benchmark for DS/MVDR/MWF.

Inference uses only mixture; clean references are given to `evaluate` AFTER inference
for metrics and calibration audit. Do not tune calibration on the test scenes.
This is an offline replay of a causal block-streaming processor; it is NOT a
hardware real-time proof or implementation of AAR end-to-end.
"""
from __future__ import annotations
import argparse
import csv
import json
import platform
import sys
import traceback
from dataclasses import asdict
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from .data import DEFAULT_ROOT, discover, diagnose, load_scene
from .stream import STFTConfig
from .spatial import Calibration
from .experiment import evaluate

METHODS=('das','mvdr','mwf')
METRICS=('si_sdr_improvement_db','si_sdr_mean_db','stoi_mean','estoi_mean',
         'sir_improvement_db','target_component_snr_db','ild_rmse_db','ipd_rmse_deg',
         'rtf_active','p99_active_ms','overrun_active_pct')


def _ci(values:np.ndarray,seed:int,reps:int)->dict[str,Any]:
    a=np.asarray(values,dtype=float);a=a[np.isfinite(a)]
    if len(a)==0:return {'n':0,'mean':None,'median':None,'q25':None,'q75':None,'mean_ci95_lo':None,'mean_ci95_hi':None}
    # By scene; one bootstrap draw is a sample of whole scenes, not frames.
    rng=np.random.default_rng(seed)
    means=np.empty(reps)
    for j in range(reps):means[j]=np.mean(a[rng.integers(0,len(a),size=len(a))])
    return {'n':len(a),'mean':float(np.mean(a)),'median':float(np.median(a)),
            'q25':float(np.percentile(a,25)),'q75':float(np.percentile(a,75)),
            'mean_ci95_lo':float(np.percentile(means,2.5)),
            'mean_ci95_hi':float(np.percentile(means,97.5))}



def _room_ci(values:np.ndarray,rooms:np.ndarray,seed:int,reps:int)->dict[str,Any]:
    """Cluster bootstrap by room if room metadata exist; weighted over scenes."""
    v=np.asarray(values,dtype=float);r=np.asarray(rooms,dtype=str)
    good=np.isfinite(v)&(r!='')&(r!='None')
    v=v[good];r=r[good]
    names=np.unique(r)
    if len(names)<2:return {'n_rooms':len(names),'room_ci95_lo':None,'room_ci95_hi':None}
    groups=[v[r==name] for name in names]
    rng=np.random.default_rng(seed);means=np.empty(reps)
    for i in range(reps):
        ids=rng.integers(0,len(groups),size=len(groups))
        means[i]=float(np.mean(np.concatenate([groups[j] for j in ids])))
    return {'n_rooms':len(names),
            'room_ci95_lo':float(np.percentile(means,2.5)),
            'room_ci95_hi':float(np.percentile(means,97.5))}

def _metadata(root:Path)->dict[str,dict]:
    paths=[root/'clarity_CEC2_data'/'clarity_data'/'metadata'/'scenes.dev.json',
           root/'clarity_data'/'metadata'/'scenes.dev.json',
           root/'metadata'/'scenes.dev.json']
    for p in paths:
        if p.is_file():
            try:
                data=json.loads(p.read_text(encoding='utf8'))
                if isinstance(data,list):return {o['scene']:o for o in data if isinstance(o,dict) and 'scene' in o}
            except (OSError,ValueError):pass
    return {}


def _scene_tags(scene_id:str,meta:dict[str,dict])->dict:
    o=meta.get(scene_id,{})
    interferers=o.get('interferers',[])
    itypes=';'.join(sorted(set(str(i.get('type','unknown')) for i in interferers if isinstance(i,dict)))) if isinstance(interferers,list) else ''
    rotations=o.get('listener',{}).get('rotation',[])
    headspan=None
    if isinstance(rotations,list) and rotations:
        angles=[r.get('angle') for r in rotations if isinstance(r,dict) and isinstance(r.get('angle'),(float,int))]
        if angles:headspan=float(max(angles)-min(angles))
    return {'interferer_types':itypes,'room':str(o.get('room','')),
            'head_rotation_span_nominal_deg':headspan,
            'target_start_from_metadata_s': (o.get('target',{}).get('time_start',0)/44100.0 if isinstance(o.get('target',{}).get('time_start',0),(int,float)) else None)}


def _aggregate(rows:pd.DataFrame,out:Path,reps:int,seed:int)->None:
    all_stats=[]
    for (m,method),grp in rows.groupby(['microphones','method'],sort=True):
        for metric in METRICS:
            if metric not in grp:continue
            all_stats.append({'microphones':int(m),'method':method,'metric':metric,
                              **_ci(grp[metric].to_numpy(),seed,reps),
                              **_room_ci(grp[metric].to_numpy(),grp['room'].fillna('').to_numpy(),seed,reps)})
    pd.DataFrame(all_stats).to_csv(out/'aggregates.csv',index=False)
    comparisons=[]
    # Matched differences (same scene and same number of microphones).
    for m in sorted(rows.microphones.unique()):
        subset=rows[rows.microphones==m]
        for metric in METRICS:
            pivot=subset.pivot_table(index='scene',columns='method',values=metric,aggfunc='first')
            for method in ('mvdr','mwf'):
                if 'das' not in pivot or method not in pivot:continue
                pair=pivot[[method,'das']].dropna()
                diff=(pair[method]-pair['das']).to_numpy()
                room_by_scene=subset.drop_duplicates('scene').set_index('scene')['room'].fillna('')
                comparisons.append({'comparison':f'{method}-das','microphones':int(m),'metric':metric,
                                     **_ci(diff,seed,reps),
                                     **_room_ci(diff,room_by_scene.reindex(pair.index).fillna('').to_numpy(),seed,reps)})
    if set(rows.microphones.unique())=={2,6}:
        for metric in METRICS:
            for method in METHODS:
                subset=rows[rows.method==method]
                pivot=subset.pivot_table(index='scene',columns='microphones',values=metric,aggfunc='first')
                if 2 in pivot and 6 in pivot:
                    pair=pivot[[2,6]].dropna()
                    room_by_scene=subset.drop_duplicates('scene').set_index('scene')['room'].fillna('')
                    diff=(pair[6]-pair[2]).to_numpy()
                    comparisons.append({'comparison':f'{method}:6ch-2ch','microphones':'paired',
                                         'metric':metric,**_ci(diff,seed,reps),
                                         **_room_ci(diff,room_by_scene.reindex(pair.index).fillna('').to_numpy(),seed,reps)})
    pd.DataFrame(comparisons).to_csv(out/'paired_differences.csv',index=False)
    # Do not silently discard invalid calibration scenes: summarize alongside full cohort.
    cohort=[]
    for quality,group in [('all',rows),('calibration_audit_pass',rows[rows.calibration_audit_pass==True]),
                          ('calibration_audit_fail',rows[rows.calibration_audit_pass==False])]:
        for (m,method),sub in group.groupby(['microphones','method']):
            cohort.append({'subset':quality,'microphones':int(m),'method':method,
                           'n_scenes':int(len(sub)),
                           'si_sdr_impr_median_db':float(sub.si_sdr_improvement_db.median()),
                           'stoi_median':float(sub.stoi_mean.median()),
                           'rtf_active_median':float(sub.rtf_active.median())})
    pd.DataFrame(cohort).to_csv(out/'calibration_subgroups.csv',index=False)

    # Avoid representing missing or infinite values as meaningful bars.
    for metric,label in [('si_sdr_improvement_db','SI-SDR improvement (dB)'),
                         ('stoi_mean','STOI (score)'),('rtf_active','RTF active (wall seconds / audio seconds)')]:
        fig,ax=plt.subplots(figsize=(9,4))
        keys=[];vals=[];err_lo=[];err_hi=[]
        for (m,method),g in rows.groupby(['microphones','method'],sort=True):
            vals0=g[metric].to_numpy();ci=_ci(vals0,seed,reps)
            if ci['mean'] is None:continue
            keys.append(f'{method.upper()}\n{m} mic')
            vals.append(ci['mean'])
            err_lo.append(ci['mean']-ci['mean_ci95_lo'])
            err_hi.append(ci['mean_ci95_hi']-ci['mean'])
        if vals:
            ax.bar(keys,vals,yerr=[err_lo,err_hi],capsize=4)
            ax.set_ylabel(label)
            ax.set_title(f'{label} — mean and scene-bootstrap 95% CI')
            ax.grid(axis='y',alpha=.2)
            fig.tight_layout()
            fig.savefig(out/f'figure_{metric}.png',dpi=150)
        plt.close(fig)


def main(argv:list[str]|None=None)->None:
    ap=argparse.ArgumentParser(description='CEC2 paired scene benchmark, independent per-method RTF, bootstrap CIs.')
    ap.add_argument('--cec2-root',type=Path,default=DEFAULT_ROOT)
    ap.add_argument('--out',type=Path,default=Path('outputs_jaes_benchmark'))
    ap.add_argument('--n-scenes',type=int,default=100)
    ap.add_argument('--seed',type=int,default=2026)
    ap.add_argument('--channels',choices=['2','6','2,6'],default='2,6')
    ap.add_argument('--seconds',type=float,default=0.0,help='0 means full scene; truncate only for pilots')
    ap.add_argument('--min-score-s',type=float,default=1.0,
                    help='Minimum seconds after fixed calibration for objective scoring; default 1.0 (shorter results are less stable)')
    ap.add_argument('--n-fft',type=int,default=512)
    ap.add_argument('--hop',type=int,default=128)
    ap.add_argument('--noise-start',type=float,default=.15)
    ap.add_argument('--noise-end',type=float,default=1.65)
    ap.add_argument('--mix-start',type=float,default=2.20)
    ap.add_argument('--mix-end',type=float,default=3.30)
    ap.add_argument('--loading',type=float,default=.05)
    ap.add_argument('--speech-weight',type=float,default=1.)
    ap.add_argument('--audio-scenes',type=int,default=3,help='First N seeded scenes, chosen BEFORE quality scores')
    ap.add_argument('--bootstrap',type=int,default=2000)
    ap.add_argument('--list-only',action='store_true')
    ap.add_argument('--include-ids',type=Path,help='Optional newline-separated frozen scene IDs')
    args=ap.parse_args(argv)
    if args.n_scenes<1 or args.bootstrap<100:ap.error('n-scenes>=1 and bootstrap>=100 required')
    if not np.isfinite(args.min_score_s) or args.min_score_s<0.5:ap.error('min-score-s >= 0.5 required')
    all_files=discover(args.cec2_root,split='dev')
    if not all_files:
        raise SystemExit('CEC2 dev scenes not found.\n'+diagnose(args.cec2_root,'dev'))
    if args.include_ids:
        keep=set(x.strip() for x in args.include_ids.read_text(encoding='utf8').splitlines() if x.strip() and not x.startswith('#'))
        selected=[p for p in all_files if p.stem.split('_')[0] in keep]
    else:
        rng=np.random.default_rng(args.seed)
        inds=rng.permutation(len(all_files))[:min(args.n_scenes,len(all_files))]
        selected=[all_files[int(i)] for i in inds]
    if not selected:raise SystemExit('No selected scenes; verify --include-ids')
    if args.list_only:
        print(diagnose(args.cec2_root,'dev'))
        print('Selected IDs (fixed before scoring):')
        print('\n'.join(p.stem.split('_')[0] for p in selected))
        return
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    (out/'selected_scene_ids.txt').write_text('\n'.join(p.stem.split('_')[0] for p in selected)+'\n',encoding='utf8')
    config={k:(str(v) if isinstance(v,Path) else v) for k,v in vars(args).items()}
    config.update({'python':sys.version,'platform':platform.platform(),'numpy':np.__version__,
                   'generated_utc':datetime.now(timezone.utc).isoformat(),
                   'scene_population':len(all_files),'sampling':'uniform seeded scene selection; no replacement',
                   'evaluation_split':'CEC2 dev','clean_refs_in_inference':False,
                   'audio_selection':'first N structurally successful scenes in seeded order (independent of quality score)',
                   'rtf_scope':'single-method, numpy FFT/WOLA + filter application; excludes disk IO, scoring and plots',
                   'calibration_compute':'separate synchronous stage OUTSIDE timed callback; no proof of glitch-free live scheduling'})
    (out/'run_config.json').write_text(json.dumps(config,indent=2,ensure_ascii=False),encoding='utf8')
    meta=_metadata(args.cec2_root)
    cal=Calibration(noise_start_s=args.noise_start,noise_end_s=args.noise_end,
                    mix_start_s=args.mix_start,mix_end_s=args.mix_end,
                    loading=args.loading,speech_weight=args.speech_weight)
    requested=(2,6) if args.channels=='2,6' else (int(args.channels),)
    rows=[];fail=[];audit=[];audio_saved_ids=set()
    for idx,p in enumerate(selected):
        sid=p.name.split('_')[0]
        export_this_scene = len(audio_saved_ids) < args.audio_scenes
        for nmic in requested:
            try:
                scene=load_scene(p,channels=nmic,seconds=(None if args.seconds<=0 else args.seconds))
                cfg=STFTConfig(args.n_fft,args.hop,scene.fs)
                score_rows=[]
                for method in METHODS:
                    # Each method has its OWN processor and runtime profile.
                    report=evaluate(scene,cfg,cal,output=None,save_audio=False,
                                    make_figures=False,methods=(method,),min_score_s=args.min_score_s)
                    stat=report['diagnostics'];r=dict(report['scores'][0])
                    r.update({'rtf_active':stat.get('active_rtf',np.nan),
                              'p99_active_ms':stat.get('active_block_p99_ms',np.nan),
                              'max_active_ms':stat.get('active_block_max_ms',np.nan),
                              'overrun_active_pct':stat.get('active_overrun_pct',np.nan),
                              'rtf_total':stat['rtf'],
                              'calibration_build_ms':stat['calibration_build_ms_outside_callback'],
                              'calibration_audit_pass':stat['calibration_audit_pass'],
                              'cal_noise_prefix_valid':stat['cal_noise_prefix_valid'],
                              'cal_target_active_in_mix_window':stat['cal_target_active_in_mix_window'],
                              'prefix_target_to_interference_db':stat['prefix_target_to_interference_db'],
                              'mix_nrmse':stat['mix_nrmse'],
                              'algorithm_delay_ms':stat['algorithm_delay_ms'],
                              'hop_deadline_ms':stat['hop_deadline_ms'],
                              **_scene_tags(sid,meta)})
                    score_rows.append(r)
                rows.extend(score_rows)
                audit.append({'scene':sid,'microphones':nmic,'calibration_audit_pass':stat['calibration_audit_pass'],
                              'prefix_target_to_interference_db':stat['prefix_target_to_interference_db'],
                              'mix_nrmse':stat['mix_nrmse']})
                if export_this_scene:
                    # Recompute 3 methods together for plots and WAVs only.
                    # The statistics ABOVE use separate per-method streams.
                    evaluate(scene,cfg,cal,out/'listening_samples'/sid/f'{nmic}ch',
                             save_audio=True,make_figures=True,min_score_s=args.min_score_s)
                    audio_saved_ids.add(sid)
                brief=', '.join(f'{r["method"]}: {r["si_sdr_improvement_db"]:+.2f} dB / RTF {r["rtf_active"]:.3f}' for r in score_rows)
                print(f'[{idx+1}/{len(selected)}] {sid} {nmic}ch [{"valid" if stat["calibration_audit_pass"] else "AUDIT FAIL"}] {brief}',flush=True)
            except Exception as exc:
                fail.append({'scene':sid,'microphones':nmic,'error_type':type(exc).__name__,'message':str(exc)})
                print(f'FAIL {sid} {nmic}ch: {type(exc).__name__}: {exc}',flush=True)
        # Save progressive evidence, even on interrupted batch.
        if (idx+1)%5==0 or idx==len(selected)-1:
            if rows:pd.DataFrame(rows).to_csv(out/'summary.csv',index=False)
            (out/'failed.json').write_text(json.dumps(fail,indent=2),encoding='utf8')
    if not rows:raise SystemExit('All scenes failed. Check failed.json, layout and calibration windows.')
    df=pd.DataFrame(rows)
    _aggregate(df,out,args.bootstrap,args.seed)
    pd.DataFrame(audit).to_csv(out/'calibration_audit.csv',index=False)
    manifest={'selected_scenes':len(selected),'unique_successful_scenes':int(df.scene.nunique()),
              'audio_exported_scene_ids':sorted(audio_saved_ids),
              'min_score_s':args.min_score_s,
              'score_duration_s_min':float(df.score_duration_s.min()),
              'score_duration_s_median':float(df.drop_duplicates('scene').score_duration_s.median()),
              'successful_method_condition_rows':len(df),'failed_conditions':len(fail),
              'methods':list(METHODS),'channel_set':list(requested),
              'audit_pass_conditions':int(sum(1 for a in audit if a['calibration_audit_pass'])),
              'limitations':['Room-cluster bootstrap also provided when room metadata include at least two distinct rooms; scenes can share speakers.',
                             'Filtering uses a fixed interference-only prefix, not guaranteed by every CEC2 scene.',
                             'Scoring windows may be short and variable-duration; report score_duration_s, calibration validity and scene-level confidence intervals.',
                             'Elapsed wall-clock RTF in offline replay is not a hard real-time guarantee.',
                             'The B estimate is the COMPLEMENT of A, not an independently optimized B estimator.',
                             '6-channel bilateral access assumes synchronized microphones; device feasibility is unproven.']}
    (out/'report.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding='utf8')
    print('\nDONE:',out, '\n',json.dumps(manifest,indent=2,ensure_ascii=False))

if __name__=='__main__':main()
