#!/usr/bin/env python3
"""
============================================================
Logs every invitation to bid (ITB) and prints an INTERNAL Bid Tracker sheet.

Record (one per job) in the bid log JSON (default est-engine/bid-desk/bid_log.json):
    {"slug": "CALJOB", "job": "CAL the calibration job", "gc": "the GC Construction",
     "due": "YYYY-MM-DD", "received": "YYYY-MM-DD", "bid_amount": 750000.0 | null,
     "status": "open" | "submitted" | "won" | "lost" | "no-bid", "notes": ""}

Checks (bid_desk_qa):
- every record has slug, job, GC, a real due date and a known status; slugs are unique
- submitted / won / lost bids carry a bid amount (> 0)
- open bids past their due date -> MISSED DUE DATE flag; open bids due within 3 days -> DUE SOON flag
- tracker totals = sum of the rows, to the cent; win rate = won / (won + lost)

CLI:
    python3 bid_desk.py add  --slug S --job "Name" --gc "GC" --due 2026-12-20 [--amount 750000] [--status open]
    python3 bid_desk.py set  --slug S [--status won] [--amount 750000] [--due ...] [--notes ...]
    python3 bid_desk.py list
    python3 bid_desk.py sheet [--out EST-Bid-Tracker.pdf]
    python3 bid_desk.py --selftest
"""
from est_paths import EST_DATA  # noqa: E402  (repo: private data root, env EST_DATA_DIR)
import html as html_
import argparse, json, sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_LOG = HERE.parent / "bid-desk" / "bid_log.json"
STATUSES = ("open", "submitted", "won", "lost", "no-bid")
NEEDS_AMOUNT = ("submitted", "won", "lost")
DUE_SOON_DAYS = 3


def _d(s):
    return date.fromisoformat(s)


def load(path=DEFAULT_LOG):
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else []


def save(log, path=DEFAULT_LOG):
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    errs = validate(log)
    if errs:
        raise ValueError("bid log not saved: " + "; ".join(errs))
    p.write_text(json.dumps(log, indent=1))
    return p


def validate(log):
    errs, seen = [], set()
    for r in log:
        s = r.get("slug") or "?"
        for k in ("slug", "job", "gc", "due"):
            if not r.get(k):
                errs.append(f"{s}: missing {k}")
        if s in seen:
            errs.append(f"{s}: duplicate slug")
        seen.add(s)
        try:
            _d(r.get("due", ""))
        except ValueError:
            errs.append(f"{s}: due date not YYYY-MM-DD")
        if r.get("status") not in STATUSES:
            errs.append(f"{s}: status must be one of {STATUSES}")
        amt = r.get("bid_amount")
        if r.get("status") in NEEDS_AMOUNT and not (isinstance(amt, (int, float)) and amt > 0):
            errs.append(f"{s}: status {r.get('status')} needs a bid amount")
    return errs


def add(log, slug, job, gc, due, amount=None, status="open", received=None, notes=""):
    rec = {"slug": slug, "job": job, "gc": gc, "due": due, "received": received or date.today().isoformat(),
           "bid_amount": amount, "status": status, "notes": notes}
    new = log + [rec]
    errs = validate(new)
    if errs:
        raise ValueError("; ".join(errs))
    return new


def update(log, slug, **chg):
    new = [dict(r) for r in log]
    hit = [r for r in new if r["slug"] == slug]
    if not hit:
        raise KeyError(f"no bid {slug}")
    for k, v in chg.items():
        if v is not None:
            hit[0]["bid_amount" if k == "amount" else k] = v
    errs = validate(new)
    if errs:
        raise ValueError("; ".join(errs))
    return new


def flags(r, today=None):
    today = today or date.today()
    if r["status"] != "open":
        return []
    due = _d(r["due"])
    if due < today:
        return ["MISSED DUE DATE"]
    if (due - today).days <= DUE_SOON_DAYS:
        return ["DUE SOON"]
    return []


def summary(log, today=None):
    cents = lambda x: int(round((x or 0) * 100))
    by = {s: [r for r in log if r["status"] == s] for s in STATUSES}
    won, lost = len(by["won"]), len(by["lost"])
    return {"count": len(log),
            "by_status": {s: len(v) for s, v in by.items()},
            "bid_total": sum(cents(r.get("bid_amount")) for r in log) / 100,
            "won_total": sum(cents(r.get("bid_amount")) for r in by["won"]) / 100,
            "open_pipeline": sum(cents(r.get("bid_amount")) for r in by["open"] + by["submitted"]) / 100,
            "win_rate": round(100 * won / (won + lost), 1) if won + lost else None,
            "flags": {r["slug"]: flags(r, today) for r in log if flags(r, today)}}


def bid_desk_qa(log, S=None, today=None):
    """Returns list of issues (empty = pass). Re-adds every total in integer cents."""
    issues = validate(log)
    S = S or summary(log, today)
    cents = lambda x: int(round((x or 0) * 100))
    if S["count"] != len(log) or sum(S["by_status"].values()) != len(log):
        issues.append("status counts do not add up to the number of bids")
    if cents(S["bid_total"]) != sum(cents(r.get("bid_amount")) for r in log):
        issues.append("bid total != sum of rows")
    if cents(S["won_total"]) + sum(cents(r.get("bid_amount")) for r in log if r["status"] != "won") != cents(S["bid_total"]):
        issues.append("won total does not reconcile")
    return issues


PAGE_1, PAGE_N = 24, 28   # rows per page when no name wraps


def _money(x):
    return "&mdash;" if x in (None, 0) else f"${x:,.0f}"


def build_html(log, today=None, fit=1.0):
    today = today or date.today()
    S = summary(log, today)
    from pm_summary_template import FOOT, _logo_uri
    lp = next((q for q in (HERE.parent / "brand" / "logo.png", Path(EST_DATA + "/est-engine/brand/logo.png")) if q.exists()), None)
    logo = _logo_uri(str(lp)) if lp else ""
    e = lambda x: html_.escape(str(x))
    rows = [
        f'<tr><td><b>{e(r["job"])}</b><div class="mut">{e(r["slug"])}</div></td><td>{e(r["gc"])}</td><td>{r["due"]}</td>'
        f'<td class="st {r["status"]}">{r["status"].upper()}</td><td class="r">{_money(r.get("bid_amount"))}</td>'
        f'<td class="fl">{" ".join(flags(r, today))}</td></tr>'
        for r in sorted(log, key=lambda r: r["due"])]
    # the list flows onto as many pages as it needs (one page held 25 bids and the rest vanished without a word)
    p1, pn = int(PAGE_1 * fit), int(PAGE_N * fit)
    chunks = [rows[:p1]] + [rows[i:i + pn] for i in range(p1, len(rows), pn)]
    wr = "&mdash;" if S["win_rate"] is None else f'{S["win_rate"]}%'
    tiles = "".join(f'<div class="t"><div class="n">{v}</div><div class="l">{k}</div></div>' for k, v in [
        ("Bids logged", S["count"]), ("Open / submitted", S["by_status"]["open"] + S["by_status"]["submitted"]),
        ("Won", S["by_status"]["won"]), ("Win rate", wr), ("Open pipeline", _money(S["open_pipeline"]))])
    css = """
    @page{size:8.5in 11in;margin:0}*{box-sizing:border-box;margin:0;padding:0}
    body{font-family:Inter,sans-serif;color:#141A33;-webkit-print-color-adjust:exact;print-color-adjust:exact}
    .page{width:8.5in;height:11in;position:relative;overflow:hidden}
    .foot{position:absolute;left:.5in;right:.5in;bottom:0;border-top:1px solid #E3E6F0;padding:11px 0;display:flex;justify-content:space-between;font-size:7.4px;color:#5B6280}
    .page+.page{break-before:page}.bd{padding:.45in .5in}.hd{display:flex;align-items:center;gap:18px;border-bottom:3px solid #E0A526;padding-bottom:12px}
    .hd img{height:52px}.hd .a{font:700 20px Inter,sans-serif;color:#0B1650}.hd .b{font-size:9px;letter-spacing:.14em;color:#1F4E79;font-weight:700}
    .tl{display:flex;gap:10px;margin:16px 0}.t{flex:1;border:1px solid #E3E6F0;border-top:4px solid #1F4E79;border-radius:6px;padding:9px 10px}
    .t .n{font:700 18px Inter,sans-serif;color:#0B1650}.t .l{font-size:8px;color:#5B6280;margin-top:3px}
    table.bt{width:100%;border-collapse:collapse;font-size:9px}table.bt th{background:#0B1650;color:#fff;text-align:left;padding:6px}
    table.bt td{border-bottom:1px solid #E3E6F0;padding:6px;vertical-align:top}.r{text-align:right}.mut{color:#5B6280;font-size:7.5px}
    .st{font-weight:700}.won{color:#17703A}.lost{color:#A12B2B}.open{color:#1F4E79}.fl{color:#A12B2B;font-weight:700}
    """
    th = '<tr><th>Job</th><th>GC</th><th>Due</th><th>Status</th><th class="r">Bid</th><th>Flags</th></tr>'
    head = (f'<div class="hd">{"<img src=" + chr(34) + logo + chr(34) + ">" if logo else ""}'
            f'<div><div class="b">BID DESK &middot; INTERNAL</div><div class="a">Bid Tracker &mdash; {today.isoformat()}</div></div></div>')
    pages = "".join(
        f'<div class="page"><div class="bd">{head}{f"<div class=tl>{tiles}</div>" if i == 0 else "<div class=tl></div>"}'
        f'<table class="bt">{th}{"".join(c)}</table></div><div class="foot"><div>{FOOT}</div><div>Bid Tracker &nbsp;&bull;&nbsp; Internal '
        f'&nbsp;&bull;&nbsp; Page {i + 1} of {len(chunks)}</div></div></div>' for i, c in enumerate(chunks))
    return f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body>{pages}</body></html>'


def build_sheet(log, out_pdf, today=None):
    issues = bid_desk_qa(log, today=today)
    if issues:
        raise ValueError("Bid Desk QA failed: " + "; ".join(issues))
    out_pdf = Path(out_pdf); html = out_pdf.with_suffix(".html")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = b.new_page()
        for fit in (1.0, 0.75, 0.5, 0.3):   # fewer rows per page until long names fit above the footer
            html.write_text(build_html(log, today, fit), encoding="utf-8"); pg.goto(html.resolve().as_uri())
            cut = pg.evaluate("""[...document.querySelectorAll('.page')].filter(p => p.querySelector('table.bt').getBoundingClientRect().bottom
                                 > p.querySelector('.foot').getBoundingClientRect().top).length""")
            if not cut:
                break
        pg.pdf(path=str(out_pdf), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    if cut:
        raise ValueError(f"bid tracker: rows hidden on {cut} page(s) - shorten the job / GC names")
    return out_pdf


def selftest():
    t = date(2026, 12, 12)
    log = add([], "CALJOB", "CAL the calibration job", "the GC Construction", "2026-12-01", 750000, "submitted")
    log = add(log, "WH1", "Logistics Warehouse", "GC Alpha", "2026-12-14")
    log = add(log, "APT", "Oak Terrace Apartments", "GC Beta", "2026-12-05")
    log = add(log, "OLD", "Past job", "GC Gamma", "2026-10-01", 410500, "won")
    log = add(log, "LST", "Lost job", "GC Delta", "2026-09-01", 300000, "lost")
    S = summary(log, t)
    checks = [
        ("validate clean", validate(log) == []),
        ("QA clean", bid_desk_qa(log, today=t) == []),
        ("due soon flag", S["flags"].get("WH1") == ["DUE SOON"]),
        ("missed due flag", S["flags"].get("APT") == ["MISSED DUE DATE"]),
        ("no flag on submitted", "CALJOB" not in S["flags"]),
        ("win rate 50%", S["win_rate"] == 50.0),
        ("bid total to the cent", S["bid_total"] == 1460500.0),
        ("pipeline = open + submitted", S["open_pipeline"] == 750000.0),
    ]
    for bad, kw in [("won without amount", dict(slug="X", job="j", gc="g", due="2026-12-20", status="won")),
                    ("bad date", dict(slug="Y", job="j", gc="g", due="12/20/2026")),
                    ("bad status", dict(slug="Z", job="j", gc="g", due="2026-12-20", status="maybe")),
                    ("duplicate slug", dict(slug="CALJOB", job="j", gc="g", due="2026-12-20"))]:
        try:
            add(log, **kw); ok = False
        except ValueError:
            ok = True
        checks.append((f"rejects {bad}", ok))
    log2 = update(log, "WH1", status="won", amount=150000)
    checks.append(("update to won", summary(log2, t)["by_status"]["won"] == 2))
    try:
        update(log, "WH1", status="lost"); checks.append(("rejects lost without amount", False))
    except ValueError:
        checks.append(("rejects lost without amount", True))
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = save(log, Path(d) / "log.json")
        checks.append(("save/load round trip", load(p) == log))
        pdf = build_sheet(log, Path(d) / "EST-Bid-Tracker-TEST.pdf", today=t)
        checks.append(("tracker sheet built", pdf.exists() and pdf.stat().st_size > 5000))
    fails = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print(("PASS " if ok else "FAIL ") + n)
    print(f"BID DESK SELFTEST: {len(checks) - len(fails)}/{len(checks)} " + ("PASS" if not fails else "FAIL"))
    return not fails


def main(argv=None):
    if argv and argv[0] == "--selftest" or (argv is None and sys.argv[1:2] == ["--selftest"]):
        sys.exit(0 if selftest() else 1)
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["add", "set", "list", "sheet"])
    ap.add_argument("--log", default=str(DEFAULT_LOG))
    for k in ("slug", "job", "gc", "due", "status", "notes", "out"):
        ap.add_argument("--" + k)
    ap.add_argument("--amount", type=float)
    a = ap.parse_args(argv)
    log = load(a.log)
    if a.cmd == "add":
        save(add(log, a.slug, a.job, a.gc, a.due, a.amount, a.status or "open", notes=a.notes or ""), a.log)
    elif a.cmd == "set":
        if a.status and a.status != "open":   # 2.5: submitted / won / lost / no-bid = chief estimator only
            import team
            try:
                team.require("mark_sent")
            except team.NotAllowed as e:
                print(f"REFUSED - {e}"); sys.exit(6)
        save(update(log, a.slug, status=a.status, amount=a.amount, due=a.due, notes=a.notes), a.log)
    elif a.cmd == "list":
        print(json.dumps(summary(log), indent=1))
    else:
        print(build_sheet(log, a.out or str(Path(a.log).with_name("EST-Bid-Tracker.pdf"))))


if __name__ == "__main__":
    main()
