"""diagnostic-013: one-time gate for the final test split (EARS p102-p107).

Every pipeline stage refuses the test split by default. A final-test run is possible only
with an unlock file that names, before any test audio is opened, the commit of the frozen
analysis and the networks to score (``runs/diagnostic-013/FINAL_TEST.md``). Its SHA-256
goes into every manifest of the run, so each later stage checks the same unlock, and a
second freeze over the same output folder fails (``mkdir(exist_ok=False)``).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

TEST_SPEAKERS = tuple(f"p{i:03d}" for i in range(102, 108))
UNLOCK_KEYS = ("kind", "analysis_commit", "nets", "decided_by", "date")
KIND = "jaes final test unlock (diagnostic-013)"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_unlock(path: Path) -> dict:
    """Validate the unlock file; return its content and digest."""
    unlock = json.loads(Path(path).read_text(encoding="utf-8"))
    missing = [k for k in UNLOCK_KEYS if not unlock.get(k)]
    if missing:
        raise ValueError(f"final-test unlock lacks {missing}")
    if unlock["kind"] != KIND:
        raise ValueError("not a final-test unlock file")
    if not re.fullmatch(r"[0-9a-f]{40}", unlock["analysis_commit"]):
        raise ValueError("analysis_commit must be a full 40-hex commit")
    if not isinstance(unlock["nets"], list) or not all(isinstance(n, str) for n in unlock["nets"]):
        raise ValueError("nets must be a list of network names")
    return dict(unlock_sha256=_sha256(Path(path)), analysis_commit=unlock["analysis_commit"],
                nets=unlock["nets"], decided_by=unlock["decided_by"], date=unlock["date"])


def check_manifest(manifest: dict, unlock_path: Path | None) -> None:
    """A manifest of the test split is usable only with the unlock it was frozen with."""
    if manifest.get("split") != "test":
        return
    record = manifest.get("final_test")
    if not record or unlock_path is None:
        raise ValueError("test split blocked: pass the --final-test unlock the run was frozen with")
    if read_unlock(unlock_path)["unlock_sha256"] != record["unlock_sha256"]:
        raise ValueError("final-test unlock differs from the one the run was frozen with")


def allowed_splits(base: tuple[str, ...], manifest: dict) -> tuple[str, ...]:
    """Splits a stage may open for this manifest: the base ones, plus test for a gated run."""
    return ("test",) if manifest.get("split") == "test" and manifest.get("final_test") else base
