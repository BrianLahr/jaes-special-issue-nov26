from __future__ import annotations
import argparse,csv,json
from pathlib import Path
import numpy as np
from .data import DEFAULT_ROOT,discover,load_scene,diagnose
from .stream import STFTConfig
from .spatial import Calibration
from .experiment import evaluate

def main():
    p=argparse.ArgumentParser(description='CEC2 causal spatial beamforming benchmark (DAS/MVDR/MWF).')
    p.add_argument('--cec2-root',type=Path,default=DEFAULT_ROOT)
    p.add_argument('--diagnose',action='store_true',help='Show discovered directory layout and 5 example filenames, then exit')
    p.add_argument('--split',choices=['dev','train'],default='dev')
    p.add_argument('--out',type=Path,default=Path('outputs_jaes_sep'))
    p.add_argument('--scene-id',type=str)
    p.add_argument('--n-scenes',type=int,default=1)
    p.add_argument('--seconds',type=float,default=8.0)
    p.add_argument('--channels',type=int,choices=(2,6),default=2)
    p.add_argument('--n-fft',type=int,default=512)
    p.add_argument('--hop',type=int,default=128)
    p.add_argument('--noise-end',type=float,default=1.65)
    p.add_argument('--mix-start',type=float,default=2.20)
    p.add_argument('--mix-end',type=float,default=3.30)
    p.add_argument('--loading',type=float,default=.05)
    p.add_argument('--speech-weight',type=float,default=1.0)
    p.add_argument('--no-audio',action='store_true')
    p.add_argument('--no-plots',action='store_true')
    args=p.parse_args()
    if args.diagnose:
        print(diagnose(args.cec2_root,args.split));return
    files=discover(args.cec2_root,split=args.split)
    if args.scene_id:files=[x for x in files if x.name.startswith(args.scene_id+'_')]
    if not files:raise SystemExit('No scenes found.\n'+diagnose(args.cec2_root,args.split))
    rows=[];fail=[]
    for f in files:
        try:
            scene=load_scene(f,args.channels,args.seconds)
            cfg=STFTConfig(args.n_fft,args.hop,scene.fs)
            cal=Calibration(noise_end_s=args.noise_end,mix_start_s=args.mix_start,
                  mix_end_s=args.mix_end,loading=args.loading,speech_weight=args.speech_weight)
            report=evaluate(scene,cfg,cal,args.out/scene.scene_id/f'{args.channels}ch',
               save_audio=not args.no_audio,make_figures=not args.no_plots)
            rows+=report['scores']
            print(f"{scene.scene_id} [{args.channels} mics]",[(x['method'],round(x['si_sdr_mean_db'],2),round(x['stoi_mean'],3)) for x in report['scores']])
            ratio=report['diagnostics']['prefix_target_to_interference_db']
            if ratio>-25:
                print(f'  CAUTION: target is present in the assumed interference-only prefix ({ratio:.1f} dB). Calibration interpretation is compromised.')
        except Exception as ex:
            fail.append(f'{f.name}: {ex}'); print('FAIL',fail[-1])
        if len(rows)//3 + len(fail)>=args.n_scenes:break
    args.out.mkdir(parents=True,exist_ok=True)
    if rows:
        with open(args.out/'summary.csv','w',newline='',encoding='utf8') as fo:
            w=csv.DictWriter(fo,rows[0].keys());w.writeheader();w.writerows(rows)
    (args.out/'failed.json').write_text(json.dumps(fail,indent=2),encoding='utf8')
    if not rows:raise SystemExit('No successful scenes; read failed.json')

if __name__=='__main__':main()
