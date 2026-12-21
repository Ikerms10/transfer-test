#!/usr/bin/env python3
"""team.py - 2.4 multi-user safety for 10-20 estimators sharing one engine + one company folder.

  who()               the estimator: $EST_USER, else the login name
  lock(path)          exclusive, non-blocking lock (fcntl) held for a block of work; a second holder gets Busy with
                      who / since / what of the first one - never a silent wait, never two writers
  log_run(rec)        one JSON line per new_job run in <company dir>/runs/RUN-LOG.jsonl (who, when, job, status,
                      price, seconds, engine) - appended under a lock, so parallel runs never interleave a line
  runs(n)             last n runs, newest first
  track_bid(slug, price, status, who)
                      bid desk: an existing bid record gets engine_price / last_run / last_run_by (the submitted
                      bid_amount is never touched - that is the estimator's number)

  roles() / role(user) / require(action) / set_role(user, role)   (2.5) estimator vs chief estimator
                      <company>/team/roles.json; chief-only: load Company data, mark a bid sent/won/lost, change roles.
                      No roles file = solo mode (the one user is chief). Not listed = estimator. Refused -> exit 6.
Used by: company_data ingest/undo (one data change at a time), new_job (one run per job folder at a time, run log, bid desk).
CLI: python3 team.py runs [-n 20] | roles [--set USER estimator|chief]
"""
import argparse, contextlib, fcntl, getpass, json, os, time
from datetime import datetime
from pathlib import Path

import est_paths


class Busy(RuntimeError):
    pass


def who():
    return os.environ.get("EST_USER") or getpass.getuser() or "unknown"


@contextlib.contextmanager
def lock(path, what=""):
    """Hold an exclusive lock on <path> (a .lock file) for the block. Raises Busy naming the current holder."""
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(p), os.O_RDWR | os.O_CREAT, 0o664)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            try:
                h = json.loads(os.pread(fd, 4096, 0).decode() or "{}")
            except Exception:
                h = {}
            raise Busy(f"busy: {h.get('what') or 'another run'} by {h.get('who', '?')} since {h.get('since', '?')} "
                       f"(pid {h.get('pid', '?')}) - try again when it finishes")
        os.ftruncate(fd, 0)
        os.pwrite(fd, json.dumps({"who": who(), "since": datetime.now().isoformat(timespec="seconds"),
                                  "pid": os.getpid(), "what": what}).encode(), 0)
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


# ---- 2.5 roles: estimator vs chief estimator -------------------------------------------------------------------
ROLES = ("estimator", "chief")
CHIEF_ONLY = {"load_data": "load or undo Company company data (company_data ingest / undo)",
              "mark_sent": "mark a bid submitted / won / lost / no-bid on the bid desk",
              "set_roles": "change who is chief estimator"}


class NotAllowed(PermissionError):
    pass


def roles_file():
    return est_paths.company_dir() / "team" / "roles.json"


def roles():
    """{"users": {name: role}} or None when no roles file exists (solo mode: the one user is the chief)."""
    f = roles_file()
    if not f.exists():
        return None
    R = json.loads(f.read_text(encoding="utf-8") or "{}")
    return {"users": {str(k).lower(): v for k, v in (R.get("users") or {}).items() if v in ROLES}}


def role(user=None):
    R = roles()
    if R is None:
        return "chief"
    return R["users"].get(str(user or who()).lower(), "estimator")   # not listed = estimator (least access)


def require(action, user=None):
    """Raise NotAllowed unless <user> (default: who()) may do a chief-only action."""
    if action in CHIEF_ONLY and role(user) != "chief":
        raise NotAllowed(f"NOT ALLOWED: {user or who()} is an estimator; only the chief estimator can "
                         f"{CHIEF_ONLY[action]} (team/roles.json)")
    return True


def set_role(user, new_role, by=None):
    """Write <company>/team/roles.json. Creating the file: the writer must make themselves chief first."""
    if new_role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    R = roles()
    by = str(by or who()).lower()
    if R is None:
        if str(user).lower() != by or new_role != "chief":
            raise NotAllowed("no roles file yet: the first entry must make yourself chief (team.py roles --set <you> chief)")
        R = {"users": {}}
    else:
        require("set_roles", by)
    R["users"][str(user).lower()] = new_role
    if "chief" not in R["users"].values():
        raise NotAllowed("refused: the team must keep at least one chief estimator")
    f = roles_file(); f.parent.mkdir(parents=True, exist_ok=True)
    with lock(f.with_suffix(".lock"), "roles update"):
        f.write_text(json.dumps({**R, "updated_by": by, "updated": datetime.now().isoformat(timespec="seconds")}, indent=1),
                     encoding="utf-8")
    return R


def _runlog():
    return est_paths.company_dir() / "runs" / "RUN-LOG.jsonl"


def log_run(rec):
    f = _runlog(); f.parent.mkdir(parents=True, exist_ok=True)
    row = {"when": datetime.now().isoformat(timespec="seconds"), "who": who(), **rec}
    with open(f, "a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            fh.write(json.dumps(row, default=str) + "\n"); fh.flush()
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)
    return row


def runs(n=20):
    f = _runlog()
    if not f.exists():
        return []
    rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    return rows[::-1][:n]


def bid_log_path():
    import bid_desk
    return Path(os.environ["EST_COMPANY_DIR"]) / "bid-desk" / "bid_log.json" if os.environ.get("EST_COMPANY_DIR") \
        else bid_desk.DEFAULT_LOG


def track_bid(slug, price, status, by=None, path=None):
    """Record the engine's latest run on an existing bid-desk record. Returns True when a record was updated."""
    import bid_desk as BD
    p = Path(path or bid_log_path())
    if not p.exists():
        return False
    with lock(p.with_suffix(".lock"), "bid desk update"):
        log = BD.load(p)
        if not any(r.get("slug") == slug for r in log):
            return False
        for r in log:
            if r.get("slug") == slug:
                r["engine_price"] = price
                r["last_run"] = f"{datetime.now():%Y-%m-%d %H:%M} {status}"
                r["last_run_by"] = by or who()
        BD.save(log, p)
    return True


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="team run log")
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("runs"); r.add_argument("-n", type=int, default=20)
    ro = sp.add_parser("roles"); ro.add_argument("--set", nargs=2, metavar=("USER", "ROLE"))
    a = ap.parse_args()
    if a.cmd == "roles":
        try:
            if a.set:
                set_role(*a.set)
        except NotAllowed as e:
            print(e); raise SystemExit(6)
        R = roles()
        print(json.dumps({"you": who(), "your_role": role(), "mode": "solo (no roles file)" if R is None else "team",
                          **(R or {})}, indent=1))
        raise SystemExit(0)
    for x in runs(a.n):
        print(f"{x['when']}  {x['who']:<12} {x.get('slug', '?'):<16} {x.get('status', '?'):<14} "
              f"{x.get('price') or '':>12}  {x.get('seconds', '')}s  engine {x.get('engine', '?')}")
