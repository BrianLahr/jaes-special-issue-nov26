"""Set --max-hours 15 -> 3 on the still-queued diagnostic-010 training jobs (#167-#170). Dry run unless --apply."""
import json, sqlite3, sys

DB = r"D:\brian\Python\GpuQueue\data\queue.sqlite3"
IDS = (167, 168, 169, 170)
apply = "--apply" in sys.argv
db = sqlite3.connect(DB, timeout=15, isolation_level=None)
db.execute("PRAGMA busy_timeout=15000")
db.execute("BEGIN IMMEDIATE")
try:
    for jid in IDS:
        name, state, args = db.execute("SELECT name,state,args FROM jobs WHERE id=?", (jid,)).fetchone()
        a = json.loads(args)
        i = a.index("--max-hours")
        print(jid, name, state, "max-hours", a[i + 1])
        if state != "queued" or "-train-" not in name:
            raise SystemExit(f"refusing: #{jid} is {state} / {name}")
        a[i + 1] = "3"
        if apply:
            db.execute("UPDATE jobs SET args=? WHERE id=? AND state='queued'", (json.dumps(a), jid))
    db.execute("COMMIT" if apply else "ROLLBACK")
except BaseException:
    db.execute("ROLLBACK")
    raise
for jid in IDS:
    print(jid, db.execute("SELECT args FROM jobs WHERE id=?", (jid,)).fetchone()[0][-90:])
