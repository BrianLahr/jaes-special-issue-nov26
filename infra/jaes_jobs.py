"""Single-GPU FIFO queue for an authenticated, locally managed Windows workstation.

No web listener. Submit and inspect over SSH using the same OS account.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
STATE = Path(os.environ.get("JAES_STATE_DIR", str(ROOT / ".local_jobs"))).resolve()
DB = STATE / "jobs.sqlite3"
REPOS = {"jaes": ROOT, "tiresias": Path(os.environ.get("TIRESIAS_REPO", str(ROOT.parent / "tiresias_aar_benchmark"))).resolve()}


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    STATE.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=30, isolation_level=None)
    db.execute("PRAGMA busy_timeout=30000")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS jobs (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, repo TEXT NOT NULL,
        argv TEXT NOT NULL, revision TEXT NOT NULL, status TEXT NOT NULL,
        created TEXT NOT NULL, started TEXT, ended TEXT, exit_code INTEGER,
        message TEXT, pid INTEGER)""")
    return db


def revision(repo: Path) -> str:
    return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()


def submit(args: argparse.Namespace) -> None:
    repo = REPOS[args.repo]
    if not (repo / ".git").exists():
        raise SystemExit(f"Clone ausente ou inválido: {repo}")
    argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
    if not argv:
        raise SystemExit("Passe o programa depois de -- (ex.: -- python -m modulo ...)")
    dirty = subprocess.check_output(["git", "-C", str(repo), "status", "--porcelain"], text=True)
    if dirty and not args.allow_dirty:
        raise SystemExit("Repo tem mudanças não commitadas; faça commit ou use --allow-dirty (perde reprodutibilidade).")
    rev = revision(repo)
    with connect() as db:
        cur = db.execute("INSERT INTO jobs(name,repo,argv,revision,status,created,message) VALUES(?,?,?,?,?,?,?)",
                         (args.name, args.repo, json.dumps(argv, ensure_ascii=False), rev,
                          "queued", now(), "dirty checkout" if dirty else None))
        print(f"Enfileirado #{cur.lastrowid} em {args.repo}@{rev[:12]}; saída: {STATE / 'runs' / str(cur.lastrowid)}")


def notify(text: str) -> None:
    secret = STATE / "telegram.json"
    if not secret.exists():
        return
    try:
        data = json.loads(secret.read_text(encoding="utf-8"))
        url = "https://api.telegram.org/bot" + data["token"] + "/sendMessage"
        payload = urllib.parse.urlencode({"chat_id": data["chat_id"], "text": text[:3900]}).encode()
        with urllib.request.urlopen(urllib.request.Request(url, data=payload), timeout=12) as response:
            if response.status != 200:
                raise RuntimeError("HTTP inesperado")
    except Exception as exc:
        print(f"Aviso Telegram não entregue: {type(exc).__name__}", file=sys.stderr, flush=True)


def worker(args: argparse.Namespace) -> None:
    # One worker per state directory. The OS lock is released after crashes.
    STATE.mkdir(parents=True, exist_ok=True)
    lock = open(STATE / "worker.lock", "a+b")
    lock.seek(0)
    if lock.read(1) == b"":
        lock.write(b"0"); lock.flush()
    lock.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise SystemExit("Já existe um worker para esta fila.")
    with connect() as db:
        # Never silently replay a job after worker or OS crash.
        db.execute("UPDATE jobs SET status='interrupted',ended=?,message='worker stopped; inspect process/GPU before retry' WHERE status='running'", (now(),))
        print(f"Fila ativa em {STATE}; Ctrl+C encerra após sinalizar o processo corrente.", flush=True)
        while True:
            db.execute("BEGIN IMMEDIATE")
            job = db.execute("SELECT id,name,repo,argv,revision FROM jobs WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
            if job:
                db.execute("UPDATE jobs SET status='running',started=? WHERE id=?", (now(), job[0]))
            db.execute("COMMIT")
            if job is None:
                time.sleep(args.poll)
                continue
            jid, name, repo_key, argv_json, pinned = job
            repo = REPOS[repo_key]
            run_dir = STATE / "runs" / str(jid)
            run_dir.mkdir(parents=True, exist_ok=True)
            argv = [part.replace("{run_dir}", str(run_dir)) for part in json.loads(argv_json)]
            manifest = {"id": jid, "name": name, "repository": repo_key, "revision": pinned,
                        "argv": argv, "created_utc": now(), "python": sys.version, "host": os.environ.get("COMPUTERNAME", "unknown")}
            (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
            if not repo.exists() or revision(repo) != pinned:
                db.execute("UPDATE jobs SET status='blocked',ended=?,message=? WHERE id=?",
                           (now(), "checkout HEAD mudou desde a submissão; reenvie o job após revisar", jid))
                notify(f"JAES #{jid} BLOQUEADO: commit do repo mudou. {name}")
                continue
            env = os.environ.copy()
            env.update({"PYTHONUNBUFFERED": "1", "JAES_RUN_DIR": str(run_dir), "CUDA_VISIBLE_DEVICES": "0"})
            status, code, message = "failed", None, None
            try:
                with (run_dir / "stdout.log").open("wb") as output, (run_dir / "stderr.log").open("wb") as error:
                    proc = subprocess.Popen(argv, cwd=repo, env=env, stdout=output, stderr=error, shell=False)
                    db.execute("UPDATE jobs SET pid=? WHERE id=?", (proc.pid, jid))
                    code = proc.wait()
                status = "succeeded" if code == 0 else "failed"
            except KeyboardInterrupt:
                if "proc" in locals() and proc.poll() is None:
                    proc.terminate()
                    try: proc.wait(timeout=10)
                    except subprocess.TimeoutExpired: proc.kill(); proc.wait()
                status, message = "interrupted", "worker interrupted"
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
            db.execute("UPDATE jobs SET status=?,ended=?,exit_code=?,message=?,pid=NULL WHERE id=?",
                       (status, now(), code, message, jid))
            notify(f"JAES #{jid} {status.upper()} (exit={code}): {name}; {repo_key}@{pinned[:12]}. Logs: {run_dir}")
            print(f"#{jid} {status} exit={code} {run_dir}", flush=True)
            if status == "interrupted":
                return


def listing(args: argparse.Namespace) -> None:
    with connect() as db:
        for row in db.execute("SELECT id,status,name,repo,created,started,ended,exit_code,message FROM jobs ORDER BY id DESC LIMIT ?", (args.limit,)):
            print(" | ".join(str(x) if x is not None else "" for x in row))


def cancel(args: argparse.Namespace) -> None:
    with connect() as db:
        cur = db.execute("UPDATE jobs SET status='cancelled',ended=? WHERE id=? AND status='queued'", (now(), args.id))
        if cur.rowcount != 1:
            raise SystemExit("Apenas jobs enfileirados podem ser cancelados aqui.")
        print(f"Cancelado #{args.id}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    s = sub.add_parser("submit"); s.add_argument("--repo", choices=REPOS, required=True)
    s.add_argument("--name", required=True); s.add_argument("--allow-dirty", action="store_true")
    s.add_argument("argv", nargs=argparse.REMAINDER)
    w = sub.add_parser("worker"); w.add_argument("--poll", type=float, default=2.)
    l = sub.add_parser("list"); l.add_argument("--limit", type=int, default=20)
    c = sub.add_parser("cancel"); c.add_argument("id", type=int)
    a = p.parse_args()
    {"submit": submit, "worker": worker, "list": listing, "cancel": cancel}[a.action](a)


if __name__ == "__main__":
    main()
