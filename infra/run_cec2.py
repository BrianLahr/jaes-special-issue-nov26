"""Launch the imported CEC2 package from this repository root."""
import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cec2_benchmark"))
runpy.run_module("jaes_sep.benchmark", run_name="__main__")
