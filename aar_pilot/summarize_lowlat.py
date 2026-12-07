"""Per-scene and per-condition summary of validation-lowlat-128 vs validation-002."""
import sys
from pathlib import Path

import pandas as pd

repo = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo))
from aar_pilot.report import case_rows  # noqa: E402

low, _ = case_rows(repo/"runs"/"validation-lowlat-128", 3)
ref, _ = case_rows(repo/"runs"/"validation-002", 3)
pd.set_option("display.width", 250, "display.max_columns", 40, "display.max_rows", 200)

cols = ["case_id", "method", "MBSTOI_UNPROC", "MBSTOI_ORACLE0", "MBSTOI_ORACLE_D", "MBSTOI_PROC",
        "B", "L_delay", "L_residual", "fallback_pct", "overruns", "block_p99_ms"]
per_scene = low[cols].sort_values(["method", "case_id"])
per_scene.to_csv(repo/"runs"/"validation-lowlat-128"/"resumo_cenas.csv", index=False)
print(per_scene.round(3).to_string(index=False))

agg = dict(B="mean", L_delay="mean", L_residual="mean", fallback_pct="mean",
           overruns="sum", block_p99_ms="max", MBSTOI_PROC="mean", MBSTOI_ORACLE_D="mean")
a = low.groupby(["method", "degrees"]).agg(agg).add_suffix("_128")
b = ref.groupby(["method", "degrees"]).agg(agg).add_suffix("_512")
cmp = a.join(b)
cmp["dB"] = cmp["B_128"] - cmp["B_512"]
cmp.reset_index().to_csv(repo/"runs"/"validation-lowlat-128"/"comparacao_validation-002.csv", index=False)
print()
print(cmp[["B_128", "B_512", "dB", "L_delay_128", "L_delay_512", "L_residual_128", "L_residual_512",
           "fallback_pct_128", "fallback_pct_512", "overruns_128", "block_p99_ms_128", "block_p99_ms_512"]]
      .round(3).to_string())
print()
for name, df in (("128", low), ("512", ref)):
    g = df.groupby("method")[["B", "L_delay", "L_residual", "fallback_pct"]].mean()
    print(name, "overall\n", g.round(3).to_string())
    print("paired B>0 count:", df.groupby("method")["B"].apply(lambda s: f"{(s > 0).sum()}/{len(s)}").to_dict())
