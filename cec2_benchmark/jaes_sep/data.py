"""CEC2 discovery & loading. Never load ground truth into an inference processor.

Official CEC2 data layout: clarity_CEC2_data/clarity_data/dev/scenes.
Source: https://claritychallenge.org/clarity/recipes/cec2/README.html
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from collections import Counter
import numpy as np
import soundfile as sf

DEFAULT_ROOT=Path(r'F:\Brian\Datasets\CEC2')

@dataclass(frozen=True)
class Scene:
    scene_id:str
    fs:int
    mixture:np.ndarray
    target:np.ndarray  # evaluation only, never given to inference
    interference:np.ndarray  # evaluation only
    paths:dict[str,str]


def candidate_roots(root:Path,split:str='dev')->list[Path]:
    """Probe exact CEC2 release paths FIRST; old versions had dev/scenes reversed."""
    root=Path(root)
    bases=(root, root/'clarity_CEC2_data', root/'clarity_CEC2_data'/'clarity_data', root/'clarity_data')
    candidates=[]
    for base in bases:
        for path in (base/split/'scenes',base/split,base/'scenes'/split,base/'scenes',base):
            if path not in candidates:candidates.append(path)
    return candidates


def _mixtures_at(base:Path)->list[Path]:
    """CEC2 releases use *_mix_CH1.wav; accept legacy *_mixed_CH1.wav too.

    Keep one file per scene, preferring the official *_mix_CH1.wav if both
    names are present. Never confuse source WAVs with rendered scenes.
    """
    by_scene:dict[str,Path]={}
    for suffix in ('_mixed_CH1.wav','_mix_CH1.wav'):
        for path in sorted(base.glob(f'S*{suffix}')):
            sid=path.name.split('_',1)[0]
            by_scene[sid]=path
    return [by_scene[s] for s in sorted(by_scene)]


def discover(root:Path,limit:int=0,split:str='dev')->list[Path]:
    root=Path(root)
    if not root.exists():
        raise FileNotFoundError(f'CEC2 root not found: {root} (check the drive is mounted)')
    if split not in ('dev','train'):
        raise ValueError('Only dev or train may be searched; eval does not contain ground-truth components')
    for base in candidate_roots(root,split):
        if base.is_dir():
            found=_mixtures_at(base)
            if found:return found[:limit] if limit>0 else found
    # Unconventional layouts: recursive discovery, but only after known paths fail.
    found_by_scene:dict[str,Path]={}
    for suffix in ('_mixed_CH1.wav','_mix_CH1.wav'):
        for f in sorted(root.rglob(f'S*{suffix}')):
            # Keep split-specific scene locations only when available.
            found_by_scene[str(f.parent / f.name.split('_',1)[0])]=f
    found=sorted(found_by_scene.values())
    # Avoid using training data unintentionally when the caller requested dev.
    split_hits=[p for p in found if split.lower() in (x.lower() for x in p.parts)]
    if split_hits:
        found=split_hits
    elif any(x.lower() in ('dev','train') for p in found for x in p.parts):
        # Do not silently use train when dev was requested (or the reverse).
        found=[]
    return found[:limit] if limit>0 else found


def diagnose(root:Path,split:str='dev')->str:
    r=Path(root); lines=[f'CEC2 root: {r}',f'Exists: {r.exists()}']
    for base in candidate_roots(r,split):
        lines.append(f'{"FOUND" if base.is_dir() else "-----"} {base}')
        if base.is_dir():
            n=len(_mixtures_at(base))
            if n:lines.append(f'      {n} candidate mixtures in this directory')
    if r.is_dir():
        files=discover(r,split=split)
        lines.append(f'Discovered mixtures: {len(files)}')
        lines.extend(str(p) for p in files[:5])
        if files:
            p=files[0]; sid=p.name.split('_')[0]
            for ch in range(1,4):
                for kind in ('mix','target','interferer'):
                    if kind=='mix':
                        options=[p.parent/f'{sid}_{suffix}_CH{ch}.wav' for suffix in ('mix','mixed')]
                        f=next((o for o in options if o.is_file()),options[0])
                    else:f=p.parent/f'{sid}_{kind}_CH{ch}.wav'
                    lines.append(f'  {"OK" if f.exists() else "MISSING"} {f.name}')
    return '\n'.join(lines)


def _read_stereo(path:Path)->tuple[np.ndarray,int]:
    audio,fs=sf.read(str(path),always_2d=True,dtype='float64')
    if audio.shape[1]!=2:raise ValueError(f'{path}: expected stereo (L,R), got {audio.shape}')
    if not np.all(np.isfinite(audio)):raise ValueError(f'{path}: non-finite samples')
    return audio,int(fs)


def load_scene(mixed_ch1:Path,channels:int=2,seconds:float|None=None)->Scene:
    if channels not in (2,6):raise ValueError('channels must be 2 (CH1 L/R) or 6 (CH1/CH2/CH3 L/R)')
    mixed_ch1=Path(mixed_ch1)
    base=mixed_ch1.parent
    scene_id=mixed_ch1.name.split('_')[0]
    if not scene_id.startswith('S'):raise ValueError(f'Bad CEC2 scene ID: {scene_id}')
    mats=[];refs=[];ints=[];paths={};fs_values=[];lengths=[]
    for ch in ([1] if channels==2 else [1,2,3]):
        vals=[]
        for kind in ('mixed','target','interferer'):
            if kind=='mixed':
                options=[base/f'{scene_id}_{name}_CH{ch}.wav' for name in ('mix','mixed')]
                p=next((f for f in options if f.is_file()),None)
                if p is None:raise FileNotFoundError(f'No mixture file for {scene_id} CH{ch}; tried {options}')
            else:
                p=base/f'{scene_id}_{kind}_CH{ch}.wav'
                if not p.is_file():raise FileNotFoundError(f'Missing {p}')
            x,fs=_read_stereo(p);vals.append(x);fs_values.append(fs);lengths.append(len(x));paths[f'{kind}_CH{ch}']=str(p)
        mats.append(vals[0]);refs.append(vals[1]);ints.append(vals[2])
    if len(set(fs_values))!=1:raise ValueError(f'Sampling-rate mismatch: {fs_values}')
    fs=fs_values[0]
    if len(set(lengths))!=1:raise ValueError(f'Unequal input lengths; refuse silent truncation: {lengths}')
    n=lengths[0]
    if seconds is not None and seconds>0:n=min(n,int(round(seconds*fs)))
    if n<fs*4:raise ValueError(f'Scene too short for fixed calibration schedule: {n/fs:.2f}s')
    return Scene(scene_id,fs,
                 np.concatenate([x[:n] for x in mats],axis=1),
                 np.concatenate([x[:n] for x in refs],axis=1),
                 np.concatenate([x[:n] for x in ints],axis=1),paths)


def find_scene(root:Path,scene_id:str|None=None,channels:int=2,seconds:float|None=None,split:str='dev')->Scene:
    files=discover(root,split=split)
    if scene_id:
        files=[p for p in files if p.name.startswith(scene_id+'_')]
    if not files:raise FileNotFoundError('No scenes found.\n'+diagnose(root,split))
    errors=[]
    for p in files:
        try:return load_scene(p,channels,seconds)
        except (FileNotFoundError,ValueError) as ex:errors.append(f'{p}: {ex}')
    raise RuntimeError('No valid complete scene: '+'; '.join(errors[:4]))
