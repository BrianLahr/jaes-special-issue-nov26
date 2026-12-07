"""Summarize the diagnostic-001 tables into compact, reproducible aggregates."""
from __future__ import annotations

import argparse
import csv
import json
import statistics as st
from pathlib import Path

METHODS = ("MASK", "AUXIVA")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def mean(values):
    return float(st.mean(values))


def sweep_summary(diag: Path) -> list[dict]:
    rows = read_json(diag / "tables" / "sweep.json")["rows"]
    grouped: dict[float, list[dict]] = {}
    for row in rows:
        for point in row["points"]:
            grouped.setdefault(point["nominal_ms"], []).append(point)
    summary = []
    for nominal in sorted(grouped):
        points = grouped[nominal]
        benefits = [p["benefit_vs_unproc"] for p in points]
        summary.append({
            "nominal_ms": nominal,
            "delay_samples": points[0]["delay_samples"],
            "effective_ms": points[0]["effective_ms"],
            "Q_mean": mean([p["Q"] for p in points]),
            "benefit_mean": mean(benefits),
            "benefit_min": min(benefits),
            "benefit_max": max(benefits),
            "n": len(points),
        })
    return summary


def method_summary(diag: Path, records: dict[str, dict]) -> dict[str, dict]:
    rows = read_json(diag / "tables" / "gated.json")["rows"]
    result = {}
    for method in METHODS:
        selected = [row for row in rows if row["method"] == method]
        unproc = [records[row["case_id"]]["scores"]["UNPROC"] for row in selected]
        result[method] = {
            "n": len(selected),
            "UNPROC_mean": mean(unproc),
            "ORACLE_D_mean": mean([row["Q_oracle_d"] for row in selected]),
            "GATED_mean": mean([row["Q_gated"] for row in selected]),
            "PROC_mean": mean([row["Q_proc"] for row in selected]),
            "ORACLE_D_vs_UNPROC": mean(
                [row["Q_oracle_d"] - u for row, u in zip(selected, unproc)]),
            "PROC_vs_UNPROC": mean(
                [row["Q_proc"] - u for row, u in zip(selected, unproc)]),
            "L_gate_mean": mean([row["L_gate"] for row in selected]),
            "L_est_mean": mean([row["L_est"] for row in selected]),
            "L_residual_mean": mean([row["L_residual"] for row in selected]),
            "closure_error_max_abs": max(abs(row["closure_error"]) for row in selected),
            "gate_fraction": mean([row["gate_fraction"] for row in selected]),
            "first_active_sample": mean([row["first_active_sample"] for row in selected]),
            "last_active_stop": mean([row["last_active_stop"] for row in selected]),
            "residual_below_zero": sum(1 for row in selected if row["L_residual"] < 0),
        }
    return result


def control_summary(diag: Path) -> dict[str, dict]:
    rows = read_json(diag / "tables" / "controls.json")["rows"]
    keys = list(rows[0]["controls"])
    summary = {}
    for key in keys:
        values = [row["controls"][key] for row in rows]
        if not all(isinstance(value, (int, float)) for value in values):
            continue
        summary[key] = {"mean": mean(values), "min": min(values), "max": max(values)}
    return summary


def main(args: argparse.Namespace) -> None:
    diag = args.diag.resolve()
    run = args.run.resolve()
    manifest = read_json(run / "manifest.json")
    records = {
        case["case_id"]: read_json(run / "records" / f"{case['case_id']}.json")
        for case in manifest["cases"]
    }
    sweep = sweep_summary(diag)
    payload = {
        "sweep": sweep,
        "methods": method_summary(diag, records),
        "controls": control_summary(diag),
    }
    (diag / "tables" / "summary.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    fields = ["nominal_ms", "delay_samples", "effective_ms", "Q_mean",
              "benefit_mean", "benefit_min", "benefit_max", "n"]
    with (diag / "tables" / "sweep_summary.csv").open(
            "w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(sweep)
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diag", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    main(args)
