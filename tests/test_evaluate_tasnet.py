"""diagnostic-008 inference stage on a synthetic frozen run (no MBSTOI)."""
import hashlib
import json
from argparse import Namespace

import numpy as np
import soundfile as sf
import torch

from aar_pilot import evaluate_tasnet as ev
from aar_pilot.tasnet import MIMOTasNet
from aar_pilot.train_tasnet import SMOKE


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fake_run(root, n=8192):
    rng = np.random.default_rng(0)
    cases = []
    (root / "records").mkdir(parents=True)
    for i in range(18):
        cid = f"c{i:02d}"
        scene = root / "scenes" / cid
        scene.mkdir(parents=True)
        a, b = rng.normal(scale=0.02, size=(2, n, 2))
        hashes = {}
        for name, x in (("source_A", a), ("source_B", b), ("mixture", a + b)):
            sf.write(scene / f"{name}.wav", x, 44100, subtype="DOUBLE")
            hashes[name] = _sha(scene / f"{name}.wav")
        (root / "records" / f"{cid}.json").write_text(json.dumps(dict(
            status="valid", input_sha256=hashes["mixture"], scores=dict(UNPROC=0.5),
            references_sha256={k: hashes[k] for k in ("source_A", "source_B")})))
        cases.append(dict(case_id=cid, dyad_index=1 + i // 6, separation_deg=20, side=1, gains=[3.16, 1.05]))
    (root / "manifest.json").write_text(json.dumps(dict(split="validation", cases=cases)))
    return _sha(root / "manifest.json")


def test_infer_writes_delivered_estimates_and_checks_causality(tmp_path):
    run = tmp_path / "run"
    digest = _fake_run(run)
    torch.manual_seed(0)
    model = MIMOTasNet(False, **SMOKE)
    ckpt = tmp_path / "best.pt"
    torch.save(dict(model=model.state_dict(), config=dict(variant="raw", smoke=True, delivery_samples=96),
                    epoch=1, val_loss=0.0), ckpt)
    out = tmp_path / "inference"
    ev.infer(Namespace(checkpoint=ckpt, run=run, manifest_sha256=digest, output=out, cpu=True))
    meta = json.loads((out / "manifest.json").read_text())
    assert len(meta["rows"]) == 18 and meta["causality_check"]["ok"]
    est, rate = sf.read(out / "scenes" / "c00" / "estimate_A.wav", always_2d=True)
    assert rate == 44100 and est.shape == (8192, 2)
    assert np.all(est[:ev.DELIVERY] == 0)  # nothing is delivered before the schedule allows


def test_effective_lag_recovers_a_known_delay():
    rng = np.random.default_rng(1)
    target = rng.normal(size=(20000, 2))
    estimate = ev.delayed(0.7 * target, 96) + 0.01 * rng.normal(size=target.shape)
    assert ev.effective_lag(estimate, target) == 96


def test_compose_matches_reinforcement_without_b():
    direct = np.ones((10, 2))
    a = np.full((10, 2), 2.0)
    y = ev.compose(direct, a, (3.0, 1.05), 1.5)
    np.testing.assert_allclose(y, 1 + 1.5 * 2 * 2)
