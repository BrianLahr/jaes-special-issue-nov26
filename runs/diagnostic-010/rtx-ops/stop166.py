"""Stop job #166 (small-raw) at the same 3 h budget the other diagnostic-010 nets get.

train_tasnet.py with --max-hours 3 stops at elapsed 3 h - 600 s margin = 10200 s. #166 was launched with
--max-hours 15, so this watcher ends it after the last full epoch that finishes by 10200 s: as soon as an
epoch row with elapsed_s >= 10200 - one epoch appears, it waits for the checkpoints to be written and kills
the job's process tree. best.pt / last.pt stay; a note is written next to them.
"""
import csv, json, subprocess, time
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(r"D:\brian\Python\jaes\brian-causal-aar-validation\diagnostic-010\small-raw")
PID = 14076
BUDGET = 3 * 3600 - 600


def rows():
    with (OUT / "log.csv").open(newline="") as f:
        return list(csv.DictReader(f))


while True:
    r = rows()
    if len(r) >= 2:
        epoch_s = float(r[-1]["elapsed_s"]) - float(r[-2]["elapsed_s"])
        if float(r[-1]["elapsed_s"]) >= BUDGET - epoch_s:
            break
    time.sleep(20)
time.sleep(45)  # best.pt and last.pt are written right after the log row
last = rows()[-1]
kill = subprocess.run(["taskkill", "/PID", str(PID), "/T", "/F"], capture_output=True, text=True)
(OUT / "stopped_at_3h.json").write_text(json.dumps(dict(
    reason="diagnostic-010 budget changed to 3 h per net (15 h total) after launch; job had --max-hours 15",
    budget_s=BUDGET, last_logged_epoch=last, killed_at=datetime.now(timezone.utc).isoformat(),
    taskkill=kill.stdout + kill.stderr), indent=1), encoding="utf-8")
