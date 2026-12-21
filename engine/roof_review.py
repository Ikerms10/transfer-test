#!/usr/bin/env python3
"""roof_review.py - 2.5 roof review: the estimator confirms the AUTOMATIC roof map (from the office or the CLI).

new_job stops with MAP NEEDED and map_assist writes <job>/map/takeoff_map.AUTO.json (every roof found on the drawing,
located by drawn shape ids) + <sheet>-AUTO.png. The review is the estimator's part, and nothing in it is a typed number:
  keep / drop each AUTO roof, give it its real name (e.g. "R1 Admin roof"),
  confirm its slope by picking one of the slope texts PRINTED on the sheet (map/HITS.json) - never a typed pitch.
apply() writes <job>/takeoff_map.json (the old one kept as takeoff_map.<stamp>.json), logs who/when in
<job>/map/REVIEW-LOG.jsonl and refuses while the job is being run (job lock -> BUSY). Then: run new_job again.
  python3 roof_review.py show  <SLUG>
  python3 roof_review.py apply <SLUG> decisions.json     ([{"auto", "keep", "name", "slope": {"sheet", "find"} | null}])
"""
import argparse, json, re, sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import est_paths  # noqa: E402

PITCH = re.compile(r"\d+(?:\.\d+)?\s*\"?\s*/\s*12\b|\d+(?:\s+\d)?/\d+\s*\"?\s*PER\s*(?:FT|FOOT)")   # a printed pitch
NAME_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,()&'/#-]{1,58}$")


def job_dir(slug):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}", slug or ""):
        raise ValueError("bad job slug")
    j = est_paths.projects_root() / slug
    if not j.is_dir():
        raise FileNotFoundError(f"no job folder {slug}")
    return j


def show(slug):
    j = job_dir(slug)
    a = j / "map" / "takeoff_map.AUTO.json"
    if not a.exists():
        return {"slug": slug, "status": "NO AUTO MAP", "note": "run new_job first: it writes the automatic map when a map is needed"}
    M = json.loads(a.read_text())
    H = json.loads((j / "map" / "HITS.json").read_text()) if (j / "map" / "HITS.json").exists() else {}
    rows = M.get("_rows") or [{"name": s["name"]} for s in M["sections"]]
    return {"slug": slug, "status": "READY", "confirmed_map": (j / "takeoff_map.json").exists(),
            "roofs": rows, "slope_choices": {sh: [t for t in h.get("slope", []) if PITCH.search(t.upper())] for sh, h in H.items()},
            "pictures": sorted(p.name for p in (j / "map" / "map_assist").glob("*-AUTO.png")),
            "last_review": _last(j)}


def _last(j):
    f = j / "map" / "REVIEW-LOG.jsonl"
    if not f.exists():
        return None
    L = [x for x in f.read_text().splitlines() if x.strip()]
    return json.loads(L[-1]) if L else None


def apply(slug, decisions, who=None):
    import team
    j = job_dir(slug)
    S = show(slug)
    if S["status"] != "READY":
        raise ValueError(S["note"])
    M = json.loads((j / "map" / "takeoff_map.AUTO.json").read_text())
    by = {s["name"]: s for s in M["sections"]}
    choices = S["slope_choices"]
    out, names, errs = [], set(), []
    for d in decisions:
        sec = by.get(d.get("auto"))
        if sec is None:
            errs.append(f"unknown AUTO roof {d.get('auto')!r}"); continue
        if not d.get("keep"):
            continue
        nm = str(d.get("name") or "").strip()
        if not NAME_OK.match(nm) or "RENAME" in nm.upper():
            errs.append(f"{d['auto']}: give the roof its real name (letters, digits, spaces; not 'RENAME')"); continue
        if nm.lower() in names:
            errs.append(f"two roofs named {nm!r}"); continue
        names.add(nm.lower())
        f = json.loads(json.dumps(sec["fields"]))
        f["plan_sf"] = {k: v for k, v in f["plan_sf"].items()}
        sl = d.get("slope")
        if sl:
            sh, fnd = str(sl.get("sheet", "")), str(sl.get("find", ""))
            if fnd not in choices.get(sh, []):
                errs.append(f"{nm}: slope must be one of the texts printed on {sh or 'the sheet'} (no typed pitch)"); continue
            f["slope"] = {"slope_text": {"sheet": sh, "find": fnd}, "note": f"slope confirmed in roof review by {who or team.who()}"}
        out.append({"name": nm, "fields": f})
    if errs:
        raise ValueError("; ".join(errs))
    if not out:
        raise ValueError("keep at least one roof")
    M2 = {k: v for k, v in M.items() if k not in ("_draft", "_rows")}
    M2.update(sections=out, _about="Confirmed in roof review (2.5) from the AUTOMATIC map; locators unchanged.",
              _review={"who": who or team.who(), "when": datetime.now().isoformat(timespec="seconds"), "from": "takeoff_map.AUTO.json"})
    with team.lock(j / ".new_job.lock", f"roof review ({who or team.who()})"):
        tm = j / "takeoff_map.json"
        if tm.exists():
            tm.rename(j / f"takeoff_map.{datetime.now():%Y%m%d-%H%M%S}.json")
        tm.write_text(json.dumps(M2, indent=1), encoding="utf-8")
        with open(j / "map" / "REVIEW-LOG.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({**M2["_review"], "kept": [s["name"] for s in out],
                                 "dropped": [d["auto"] for d in decisions if not d.get("keep")]}) + "\n")
    return {"slug": slug, "status": "SAVED", "roofs": [s["name"] for s in out], "map": str(j / "takeoff_map.json"),
            "next": f"run new_job.py again for {slug} (it now uses the confirmed map)"}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="roof review of the automatic map")
    ap.add_argument("cmd", choices=["show", "apply"]); ap.add_argument("slug"); ap.add_argument("decisions", nargs="?")
    a = ap.parse_args()
    try:
        r = show(a.slug) if a.cmd == "show" else apply(a.slug, json.loads(Path(a.decisions).read_text()))
    except Exception as e:
        print(json.dumps({"status": "REFUSED", "error": str(e)})); sys.exit(2)
    print(json.dumps(r, indent=1))
