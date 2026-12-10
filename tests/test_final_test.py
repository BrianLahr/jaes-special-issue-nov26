"""diagnostic-013: the final-test split (p102-p107) opens only behind the one-time unlock."""
import json
from argparse import Namespace

import pytest
import torch

from aar_pilot import evaluate_tasnet as ev
from aar_pilot import final_test, run
from aar_pilot.tasnet import MIMOTasNet
from aar_pilot.train_tasnet import SMOKE

COMMIT = "a" * 40


def _unlock(path, **change):
    body = dict(kind=final_test.KIND, analysis_commit=COMMIT, nets=["NET-X"],
                decided_by="Brian", date="2026-12-12") | change
    path.write_text(json.dumps(body))
    return path


def test_unlock_is_validated(tmp_path):
    good = final_test.read_unlock(_unlock(tmp_path / "u.json"))
    assert good["nets"] == ["NET-X"] and len(good["unlock_sha256"]) == 64
    for bad in (dict(analysis_commit="abc"), dict(kind="other"), dict(nets=[]), dict(decided_by="")):
        with pytest.raises(ValueError):
            final_test.read_unlock(_unlock(tmp_path / "bad.json", **bad))


def test_manifest_gate(tmp_path):
    u = _unlock(tmp_path / "u.json")
    record = final_test.read_unlock(u)
    final_test.check_manifest(dict(split="validation"), None)
    with pytest.raises(ValueError):
        final_test.check_manifest(dict(split="test"), u)              # frozen without the gate
    with pytest.raises(ValueError):
        final_test.check_manifest(dict(split="test", final_test=record), None)
    final_test.check_manifest(dict(split="test", final_test=record), u)
    other = _unlock(tmp_path / "v.json", nets=["NET-Y"])
    with pytest.raises(ValueError):
        final_test.check_manifest(dict(split="test", final_test=record), other)
    assert final_test.allowed_splits(run.ALLOWED_SPLITS, dict(split="test", final_test=record)) == ("test",)
    assert final_test.allowed_splits(run.ALLOWED_SPLITS, dict(split="test")) == run.ALLOWED_SPLITS
    assert "test" not in run.ALLOWED_SPLITS


def test_test_dyads_selected_only_on_request():
    scenes = [dict(id=f"t{i}", split="test", speaker_A=a, speaker_B=b)
              for i, (a, b) in enumerate([("p102", "p103"), ("p102", "p104"), ("p104", "p105"), ("p106", "p107")])]
    scenes += [dict(id="v0", split="validation", speaker_A="p096", speaker_B="p097")]
    picked = run.select_validation_dyads(scenes, set(final_test.TEST_SPEAKERS), lambda s: True, "test")
    assert [s["id"] for s in picked] == ["t0", "t2", "t3"]
    with pytest.raises(ValueError):
        run.select_validation_dyads(scenes, set(final_test.TEST_SPEAKERS), lambda s: True)


def test_inference_refuses_test_without_unlock_or_unnamed_net(tmp_path):
    from test_evaluate_tasnet import _fake_run

    runp = tmp_path / "run"
    _fake_run(runp)
    u = _unlock(tmp_path / "u.json")
    manifest = json.loads((runp / "manifest.json").read_text())
    (runp / "manifest.json").write_text(json.dumps(manifest | dict(
        split="test", kind="diagnostic-010 mismatch", final_test=final_test.read_unlock(u))))
    torch.manual_seed(0)
    model = MIMOTasNet(False, **SMOKE)
    package = dict(model=model.state_dict(), config=dict(variant="raw", smoke=True, delivery_samples=96))
    for name in ("NET-X", "NET-Z"):
        (tmp_path / name).mkdir()
        torch.save(package, tmp_path / name / "best.pt")
    args = dict(run=runp, manifest_sha256=None, cpu=True)
    with pytest.raises(ValueError):
        ev.infer(Namespace(checkpoint=tmp_path / "NET-X" / "best.pt", output=tmp_path / "a", **args))
    with pytest.raises(ValueError):
        ev.infer(Namespace(checkpoint=tmp_path / "NET-Z" / "best.pt", output=tmp_path / "b",
                           final_test=u, **args))
    ev.infer(Namespace(checkpoint=tmp_path / "NET-X" / "best.pt", output=tmp_path / "c", final_test=u, **args))
    assert json.loads((tmp_path / "c" / "manifest.json").read_text())["split"] == "test"
