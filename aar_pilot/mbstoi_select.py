"""Choose the MBSTOI implementation for a scoring job (``--mbstoi reference|fast``).

``reference`` is pyclarity's ``clarity.evaluator.mbstoi.mbstoi`` (the default, used by every
run up to diagnostic-011). ``fast`` is ``aar_pilot/fast_mbstoi.py``: the same algorithm with
the per-(band, frame) Python loops vectorised; it agrees with the reference to ~3e-16
(runs/perf-mbstoi). The choice travels to worker processes through AAR_MBSTOI (Windows
spawns workers, which inherit the environment) and is recorded in each job's manifest.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

CHOICES = ("reference", "fast", "numba")
ENV = "AAR_MBSTOI"


def select(impl: str) -> dict:
    if impl not in CHOICES:
        raise ValueError(f"unknown MBSTOI implementation {impl!r}")
    os.environ[ENV] = impl
    return info()


def current() -> str:
    impl = os.environ.get(ENV, "reference")
    if impl not in CHOICES:
        raise ValueError(f"{ENV}={impl!r} is not one of {CHOICES}")
    return impl


def info() -> dict:
    impl = current()
    out = dict(mbstoi_implementation=impl)
    if impl in ("fast", "numba"):  # numba = fast_mbstoi with its EC search JIT-compiled (identical)
        path = Path(__file__).with_name("fast_mbstoi.py")
        out["fast_mbstoi_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    if impl == "numba":
        from importlib.metadata import version
        out["numba_version"] = version("numba")
    return out


def add_argument(parser) -> None:
    parser.add_argument("--mbstoi", choices=CHOICES, default="reference",
                        help="MBSTOI implementation: pyclarity reference (default), vectorised fast, or fast "
                             "with the EC search in Numba (numba)")
