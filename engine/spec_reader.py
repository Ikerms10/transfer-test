#!/usr/bin/env python3
"""spec_reader.py - 2.4 Div 07 spec reader: specified products, manufacturers, warranties and ratings, each cited to its
spec page, plus spec-vs-drawing checks that become RFIs.

What it reads (only Division 07 pages of the spec book, found by takeoff_run.index from the page footers):
  section     "SECTION 074113 - STANDING-SEAM METAL ROOF PANELS" -> 07 41 13, title, pages
  includes    "Section includes ..." sentences
  basis       "Basis-of-Design Product: ... provide <maker / product>"
  makers      "... provide products by one of the following:" -> the listed names (up to 8)
  warranty    "Warranty Period: 20 years ..." / "... 20 year ... guarantee" -> years + what it covers
  gauge       "0.024 inch (24 gauge)"
  uplift      UL 90 / FM 1-90 / Class 1A-120
  r_value     R-30 ... R-60
  mils        membrane / underlayment thickness in mils
Every fact = {"value", "file", "page", "text"} - the line it came from. No number is typed or guessed.

Spec-vs-drawing checks (each failure is an RFI with both citations):
  K1 a roof system priced from the drawings has a matching Div 07 section (metal -> 07 41, mod-bit -> 07 52, ...)
  K2 a Div 07 roof-system section exists for a system the drawings do not show
  K3 metal gauge on the drawings (system key, e.g. SSMR-24GA) = gauge in the metal roof section
  K4 warranty years on the drawings (general notes) = the roof section's manufacturer warranty years
  K5 insulation R-value on the drawings = R-value in the spec (when both print one)
  K6 (2.5) membrane attachment on the drawings (TPO-60-FA ...) = the only attachment the spec section names
2.5 pick_systems: a roof whose drawings name no system takes the ONE Div 07 roof section that fits its slope class
  (steep: metal / shingle / tile; low-slope: membranes / coatings), cited to the section heading; otherwise an RFI.

CLI:  python3 spec_reader.py <pdfs...> --out DIR [--takeoff takeoff.json]
"""
import argparse, json, re
from pathlib import Path

ROOF_FAMILIES = [   # system-key prefix -> Div 07 section prefixes that specify it
    (("SSMR", "METAL"), ("07 41",), "metal roof panels"),
    (("SBS", "MODBIT", "APP"), ("07 52",), "modified bitumen roofing"),
    (("TPO",), ("07 54 23",), "TPO roofing"),
    (("PVC",), ("07 54 19",), "PVC roofing"),
    (("EPDM",), ("07 53",), "EPDM roofing"),
    (("BUR",), ("07 51",), "built-up roofing"),
    (("SHINGLE",), ("07 31",), "shingles"),
    (("TILE",), ("07 32",), "roof tiles"),
    (("COAT",), ("07 56",), "fluid-applied roofing"),
]
WORDNUM = {"one": 1, "two": 2, "three": 3, "five": 5, "ten": 10, "fifteen": 15, "twenty": 20, "twenty-five": 25, "thirty": 30}
SEC_HEAD = re.compile(r"SECTION\s+(\d{2})\s?(\d{2})\s?(\d{2})(?:\.\d+)?\s*[-\u2013]\s*([A-Z][A-Z0-9 ,&/()'\-]{3,80})")
MARK = re.compile(r"^(?:[A-Z]|\d{1,2}|[a-z])[.)]\s*$")


def _lines(text):
    """Spec text -> logical lines: a bare list marker ('1.', 'A.') joins the line after it."""
    out, hold = [], None
    for ln in (x.strip() for x in text.split("\n")):
        if not ln:
            continue
        if MARK.match(ln):
            hold = ln; continue
        out.append(f"{hold} {ln}" if hold else ln); hold = None
    return out


def _years(s):
    m = re.search(r"\b(\d{1,2})\s*(?:-|\s)?\s*(?:years?|yr)\b", s, re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(" + "|".join(WORDNUM) + r")\s+years?\b", s, re.I)
    return WORDNUM[m.group(1).lower()] if m else None


def family(key_or_sec):
    """System key ('SSMR-24GA') or section number ('07 41 13') -> family label, else None."""
    s = str(key_or_sec).upper()
    for keys, secs, label in ROOF_FAMILIES:
        if s.startswith(keys) or s.startswith(secs):
            return label
    return None


def read(D, order):
    """Div 07 pages -> {"sections": {num: {...}}} with every fact cited (file, page, text)."""
    secs = {}
    for rec in [p for p in order if p["cls"] == "spec_div07"]:
        num = rec["sheet"].rsplit("-", 1)[0].strip()
        if not re.fullmatch(r"07 \d{2} \d{2}", num):
            continue
        text = D.pg(rec).get_text()
        S = secs.setdefault(num, {"number": num, "title": None, "pages": [], "includes": [], "basis": [], "makers": [],
                                  "warranty": [], "gauge": [], "uplift": [], "r_value": [], "mils": []})
        S["pages"].append([Path(rec["file"]).name, rec["page"]])
        L = _lines(text)
        cite = lambda v, t: {"value": v, "file": Path(rec["file"]).name, "page": rec["page"], "text": t[:160]}
        add = lambda k, v, t: S[k].append(cite(v, t)) if not any(x["value"] == v for x in S[k]) and len(S[k]) < 12 else None
        for i, ln in enumerate(L):
            U = ln.upper()
            m = SEC_HEAD.search(U)
            if m and not S["title"]:
                S["title"] = m.group(4).strip(" -")
                S["head"] = cite(S["title"], ln)   # 2.5: the heading line itself (spec-picked system cites it)
            for ap_ in re.finditer(r"Florida Product Approval|\bFL\s?#\s?\d{3,6}|\bNOA\b|Notice of Acceptance", ln, re.I):
                v_ = "NOA" if re.search(r"NOA|Notice of Acceptance", ap_.group(0), re.I) else "FL"   # 2.5 approvals
                S.setdefault("approval", [])
                if not any(x["value"] == v_ for x in S["approval"]):
                    S["approval"].append(cite(v_, ln))
            for a_ in re.finditer(r"\b(fully[- ]adhered|adhered|mechanically[- ](?:fastened|attached)|induction[- ]welded)\b",
                                  ln, re.I):   # 2.5 membrane attachment
                if not re.search(r"\b(?:flashing|base sheet|cover ?board|insulation)\b", ln, re.I):
                    S.setdefault("attach", [])
                    v_ = "FA" if "adher" in a_.group(1).lower() else "MF"
                    if not any(x["value"] == v_ for x in S["attach"]) and len(S["attach"]) < 6:
                        S["attach"].append(cite(v_, ln))
            m = re.search(r"section includes\s*:?\s*(.*)", ln, re.I)
            if m:
                t = m.group(1).strip(" :")
                items = [t] if len(t) > 3 else []
                if not items:   # "Section Includes:" followed by a list
                    for nxt in L[i + 1:i + 7]:
                        if re.match(r"^(?:[A-Z]\.|\d\.\d+|PART)\s", nxt) and items:
                            break
                        nm = re.sub(r"^(?:\d{1,2}|[a-z])[.)]\s*", "", nxt).strip(" .;:")
                        if 3 <= len(nm) <= 110 and not re.match(r"^(?:[A-Z]\.|\d\.\d+|PART)\s", nxt):
                            items.append(nm)
                for t in items[:5]:
                    add("includes", t.rstrip(". "), ln)
            m = re.search(r"basis[- ]of[- ]design product\s*:?\s*(.*)", ln, re.I)
            if m:
                t = " ".join([m.group(1)] + L[i + 1:i + 3])
                b = re.search(r"provide\s+(.+?)(?:\s+or\s+(?:comparable|approved|equal)|\.\s|$)", t, re.I)
                add("basis", (b.group(1) if b else t).strip(" .;:")[:120], t)
            if re.search(r"(?:manufactur|products? by|provide)[^.]{0,80}one of the following|acceptable manufacturers|"
                         r"approved manufacturers", " ".join(L[max(0, i - 1):i + 1]), re.I) and \
                    not re.search(r"tested|calculated|criteria|requirements:?$", " ".join(L[max(0, i - 1):i + 1]), re.I):
                for nxt in L[i + 1:i + 9]:
                    if re.match(r"^[A-Z]\.\s", nxt) or re.search(r"\b(shall|provide|comply|requirements|ASTM)\b|:", nxt, re.I):
                        break
                    nm = re.sub(r"^(?:\d{1,2}|[a-z])[.)]\s*", "", nxt).strip(" .;")
                    if 3 <= len(nm) <= 90:
                        add("makers", nm, nxt)
            if re.search(r"warrant|guarantee", ln, re.I) or re.match(r"(?:\S+\s)?warranty period", ln, re.I):
                t = " ".join(L[i:i + 2]) if not _years(ln) else ln
                y = _years(t)
                if y and 1 <= y <= 50 and re.search(r"warrant|guarantee", t, re.I):
                    ctx = " ".join(L[max(0, i - 4):i + 1])
                    head = next((x for x in reversed(L[max(0, i - 30):i]) if (re.match(r"(?:[A-Z]\.|\d\.\d+)\s", x) or x == x.upper())
                                 and re.search(r"warrant|guarantee", x, re.I) and not re.search(r"warranty period", x, re.I)), ctx)
                    what = "installer" if re.search(r"installer|applicator|contractor", head + " " + t, re.I) else \
                           "finish" if re.search(r"finish", head + " " + t, re.I) else "manufacturer"
                    add("warranty", {"years": y, "covers": what}, t)
            if re.search(r"thickness|sheet|panel|metal", ln, re.I) and not re.search(r"fastener|nail|screw|wire", ln, re.I):
                for g in re.finditer(r"\((\d{2})\s*gauge\)|\b(\d{2})\s*(?:ga\b|gauge\b)", ln, re.I):
                    add("gauge", int(g.group(1) or g.group(2)), ln)
            for u in re.finditer(r"\bUL\s?90\b|\bFM\s?1-\d{2,3}\b|\bClass\s1A-\s?\d{2,3}\b", ln):
                add("uplift", re.sub(r"\s+", "", u.group(0)).replace("Class", "Class "), ln)
            for r in re.finditer(r"\bR-?\s?(\d{2})\b", ln):
                if 10 <= int(r.group(1)) <= 60 and re.search(r"\broof", " ".join(L[max(0, i - 2):i + 1]), re.I):
                    add("r_value", int(r.group(1)), ln)
            for mm in re.finditer(r"\b(\d{2,3})\s*mils?\b", ln, re.I):
                add("mils", int(mm.group(1)), ln)
    return {"sections": dict(sorted(secs.items()))}


def drawing_facts(D, order):
    """General-note facts printed on the roof plan / details sheets: warranty years, R-values."""
    out = {"warranty": [], "r_value": []}
    for rec in [p for p in order if p["cls"] in ("roof_plan", "roof_details")]:
        L = _lines(D.pg(rec).get_text())
        for i, ln in enumerate(L):
            t = " ".join(L[i:i + 2])
            if re.search(r"warrant", t, re.I):
                y = _years(t)
                if y and 5 <= y <= 50 and not any(x["value"] == y for x in out["warranty"]):
                    out["warranty"].append({"value": y, "file": Path(rec["file"]).name, "page": rec["page"],
                                            "sheet": rec["sheet"], "text": t[:160]})
            for r in re.finditer(r"\(R-?\s?(\d{2})\)|\bR-(\d{2})\b", ln):
                v = int(r.group(1) or r.group(2))
                if 10 <= v <= 60 and not any(x["value"] == v for x in out["r_value"]):
                    out["r_value"].append({"value": v, "file": Path(rec["file"]).name, "page": rec["page"],
                                           "sheet": rec["sheet"], "text": ln[:160]})
    return out


def check(sched, systems, dfacts):
    """systems = {roof name: system key}. -> list of {"id", "ok", "text", "cites"}; ok False = RFI."""
    S = sched["sections"]
    roof_secs = {n: s for n, s in S.items() if family(n)}
    res = []
    fams_drawn = {}
    for roof, key in systems.items():
        f = family(key)
        if f:
            fams_drawn.setdefault(f, []).append((roof, key))
    for f, roofs in fams_drawn.items():   # K1
        hit = [n for n in roof_secs if family(n) == f]
        res.append({"id": "K1", "ok": bool(hit), "cites": [S[n]["pages"][0] for n in hit],
                    "text": (f"{', '.join(r for r, _ in roofs)}: {f} specified in {', '.join(hit)}" if hit else
                             f"{', '.join(r for r, _ in roofs)} ({roofs[0][1]}) is drawn but the Div 07 specs have no {f} "
                             f"section - confirm the specified product, warranty and attachment"),
                    "qual": None if hit else f"RFI: no Div 07 {f} section found vs drawings; priced as drawn"})
    for n, s in roof_secs.items():   # K2
        if family(n) not in fams_drawn:
            res.append({"id": "K2", "ok": False, "cites": [s["pages"][0]],
                        "text": f"Spec {n} {s['title'] or ''} ({family(n)}) is in the bid documents but no roof on the "
                                f"drawings uses it - confirm whether it is in scope",
                        "qual": f"RFI: spec {n} ({family(n)}) vs drawings showing none - not included unless confirmed"})
    for roof, key in systems.items():   # K3
        g = re.search(r"(\d{2})GA", str(key).upper())
        if not g or family(key) != "metal roof panels":
            continue
        sg = [x for n, s in roof_secs.items() if family(n) == "metal roof panels" for x in s["gauge"]]
        if sg:
            ok = any(x["value"] == int(g.group(1)) for x in sg)
            res.append({"id": "K3", "ok": ok, "cites": [[x["file"], x["page"]] for x in sg[:2]],
                        "text": f"{roof}: drawn {g.group(1)} ga, spec {', '.join(str(x['value']) + ' ga' for x in sg)}"
                                + ("" if ok else " - confirm the panel gauge"),
                        "qual": None if ok else f"RFI: metal panels drawn {g.group(1)} ga vs spec "
                                f"{'/'.join(sorted({str(x['value']) for x in sg}))} ga - priced as drawn"})
    for roof, key in systems.items():   # K6 (2.5): membrane attachment drawn vs the only attachment the spec names
        m6 = re.match(r"(TPO|PVC|EPDM)-\d+-(FA|MF)", str(key).upper())
        if not m6:
            continue
        sa = [x for n, s in roof_secs.items() if n.startswith(dict(TPO="07 54 23", PVC="07 54 19", EPDM="07 53")[m6.group(1)])
              for x in s.get("attach", [])]
        vals = sorted({x["value"] for x in sa})
        if len(vals) == 1:
            ok = vals[0] == m6.group(2)
            nm = {"FA": "fully adhered", "MF": "mechanically fastened"}
            res.append({"id": "K6", "ok": ok, "cites": [[x["file"], x["page"]] for x in sa[:1]],
                        "text": f"{roof}: drawn {nm[m6.group(2)]}, spec {nm[vals[0]]}" + ("" if ok else " - confirm attachment"),
                        "qual": None if ok else f"RFI: membrane {nm[m6.group(2)]} on drawings vs {nm[vals[0]]} in spec - priced as drawn"})
    dw = sorted({x["value"] for x in dfacts.get("warranty", [])})
    for f in fams_drawn:   # K4
        sw = [x for n, s in roof_secs.items() if family(n) == f for x in s["warranty"]
              if x["value"]["covers"] == "manufacturer"]
        if not dw or not sw:
            continue
        sy = sorted({x["value"]["years"] for x in sw})
        ok = bool(set(sy) & set(dw)) or max(dw) <= max(sy)
        res.append({"id": "K4", "ok": ok, "cites": [[x["file"], x["page"]] for x in sw[:1]] +
                    [[x["file"], x["page"]] for x in dfacts["warranty"][:1]],
                    "text": f"{f}: drawings call for a {'/'.join(map(str, dw))}-year warranty, spec "
                            f"{'/'.join(map(str, sy))}-year manufacturer warranty"
                            + ("" if ok else " - confirm which governs (bid states the warranty it carries)"),
                    "qual": None if ok else f"RFI: warranty {'/'.join(map(str, dw))}-yr on drawings vs {'/'.join(map(str, sy))}-yr "
                                            f"in specs - price follows the confirmed term"})
    dr = sorted({x["value"] for x in dfacts.get("r_value", [])})
    sr = sorted({x["value"] for s in S.values() for x in s["r_value"]})
    if dr and sr:   # K5
        ok = min(dr) >= max(sr) or set(dr) == set(sr)
        sc = [[x["file"], x["page"]] for s in S.values() for x in s["r_value"]][:1]
        res.append({"id": "K5", "ok": ok, "cites": sc + [[x["file"], x["page"]] for x in dfacts["r_value"][:1]],
                    "text": f"roof insulation: drawings R-{'/R-'.join(map(str, dr))}, spec R-{'/R-'.join(map(str, sr))}"
                            + ("" if ok else " - drawn value is below the spec minimum; confirm the insulation thickness"),
                    "qual": None if ok else f"RFI: roof insulation drawn R-{'/R-'.join(map(str, dr))} vs spec minimum "
                                            f"R-{max(sr)} - priced as drawn"})
    return res


STEEP = {"metal roof panels", "shingles", "roof tiles"}


def spec_key(num, S):
    """Div 07 roof section -> (estimator system key, why) when the spec alone fixes it, else (None, reason)."""
    f = family(num)
    mils = sorted({x["value"] for x in S.get("mils", []) if x["value"] in (45, 60, 80, 90)})
    att = sorted({x["value"] for x in S.get("attach", [])})
    if f == "metal roof panels":
        g = sorted({x["value"] for x in S.get("gauge", [])})
        return ("SSMR-24GA", "24 ga in spec") if g == [24] else (None, f"panel gauge in spec {g or 'not printed'}")
    if f == "modified bitumen roofing":
        if re.search(r"\bAPP\b|ATACTIC", S.get("title") or "", re.I):
            return None, "APP mod-bit (no APP assembly)"
        return "SBS-2PLY", "SBS mod-bit section"
    if f in ("TPO roofing", "PVC roofing"):
        fam = f.split()[0]
        ok_m = [m for m in mils if (fam, m) in (("TPO", 60), ("TPO", 80), ("PVC", 60))]
        if len(ok_m) != 1 or len(att) != 1 or (fam, ok_m[0], att[0]) == ("TPO", 80, "MF"):
            return None, f"{fam} thickness {mils or '?'} mil / attachment {att or '?'} not fixed by the spec"
        return f"{fam}-{ok_m[0]}-{att[0]}", f"{ok_m[0]} mil, {'adhered' if att[0] == 'FA' else 'mech. fastened'}"
    if f == "EPDM roofing":
        return ("EPDM-60-FA", "60 mil adhered") if mils == [60] and att == ["FA"] else (None, "EPDM thickness/attachment")
    if f == "built-up roofing":
        return "BUR-4PLY", "built-up section"
    if f == "shingles":
        return "SHINGLE-ARCH", "asphalt shingle section"
    if f == "roof tiles":
        return "TILE-CONCRETE", "roof tile section"
    if f == "fluid-applied roofing":
        t = (S.get("title") or "").upper()
        return ("SILICONE", "silicone coating") if "SILICONE" in t else ("ACRYLIC", "acrylic coating") if "ACRYLIC" in t \
            else (None, "coating chemistry not in the title")
    return None, "no estimator assembly"


def pick_systems(sched, sections, steep_of):
    """2.5 'the specs pick the roof system': a roof whose drawings name no system gets the ONE Div 07 roof-system
    section that fits its slope class (steep / low-slope), cited to the section heading. Two candidates or a spec that
    does not fix thickness / attachment / gauge -> no pick, an RFI. -> [(section, key, cite, rfi text)]"""
    if not sched:
        return []
    S = {n: s for n, s in sched["sections"].items() if family(n) and s.get("head")}
    out = []
    for sec in sections:
        if (sec.get("system") or {}).get("value") or not (sec.get("plan_sf") or {}).get("value"):
            continue
        steep = steep_of(sec)
        cand = [n for n in S if steep is None or (family(n) in STEEP) == steep]
        fams = sorted({family(n) for n in cand})
        if len(fams) != 1:
            out.append((sec, None, None, f"{sec['name']}: no roof system named on the drawings and the specs list "
                        f"{len(fams)} candidate systems ({', '.join(fams) or 'none'}) - confirm the system"))
            continue
        n = sorted(cand)[0]
        key, why = spec_key(n, S[n])
        if not key:
            out.append((sec, None, None, f"{sec['name']}: no roof system named on the drawings; spec {n} is the only "
                        f"{fams[0]} section but {why} - confirm"))
            continue
        out.append((sec, key, S[n]["head"], f"{sec['name']}: no roof system named on the drawings - priced as {key} "
                    f"from spec {n} ({why}); confirm"))
    return out


def to_md(sched, checks, title="SPEC SCHEDULE"):
    md = [f"# INTERNAL - {title} (Div 07, read from the spec book; every line cites its page)", ""]
    if not sched["sections"]:
        md += ["No Division 07 spec pages were found in the bid documents (spec book missing or not footered).", ""]
    for n, s in sched["sections"].items():
        md += [f"## {n} {s['title'] or ''}".rstrip(), f"Pages: {', '.join(f'{f} p.{p}' for f, p in s['pages'][:3])}"
               + (" ..." if len(s["pages"]) > 3 else "")]
        for k, lab in (("includes", "Includes"), ("basis", "Basis of design"), ("makers", "Listed manufacturers"),
                       ("gauge", "Gauge"), ("mils", "Thickness (mils)"), ("uplift", "Uplift / FM"), ("r_value", "R-value")):
            if s[k]:
                md.append(f"- **{lab}:** " + "; ".join(f"{x['value']} (p.{x['page']})" for x in s[k][:8]))
        if s["warranty"]:
            md.append("- **Warranties:** " + "; ".join(f"{x['value']['years']} yr {x['value']['covers']} (p.{x['page']})"
                                                       for x in s["warranty"][:6]))
        md.append("")
    md += ["## Spec vs drawings", "", "| Check | Result | Finding |", "|---|---|---|"]
    md += [f"| {c['id']} | {'OK' if c['ok'] else 'RFI'} | {c['text']} |" for c in checks]
    return "\n".join(md) + "\n"


def run(D, order, systems, out_dir, slug="JOB", sched=None):
    """Read, check, write SPEC-SCHEDULE.json + INTERNAL-Spec-Schedule-<slug>.md into out_dir. -> summary dict."""
    sched = sched or read(D, order)
    df = drawing_facts(D, order)
    ck = check(sched, systems, df)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "SPEC-SCHEDULE.json").write_text(json.dumps({"schedule": sched, "drawing": df, "checks": ck}, indent=1),
                                            encoding="utf-8")
    (out / f"INTERNAL-Spec-Schedule-{slug}.md").write_text(to_md(sched, ck), encoding="utf-8")
    makers, seen = [], set()
    for n, s in sched["sections"].items():   # one line per roof family the job prices: basis of design, else listed makers
        f = family(n)
        if not f or f in seen or f not in {family(v) for v in systems.values()}:
            continue
        src = s["basis"] or s["makers"]
        if src:
            seen.add(f)
            makers.append(f"{f.capitalize()}: {' / '.join(re.sub(r"(\d)o (Seam)", r"\1° \2", x["value"]) for x in src[:3])} (spec {n}, p.{src[0]['page']})")
    for n, s in sched["sections"].items():
        f = family(n)
        if f and f not in seen and f in {family(v) for v in systems.values()}:
            seen.add(f); makers.append(f"{f.capitalize()}: as specified in section {n}")
    quals = list(dict.fromkeys(c["qual"] for c in ck if not c["ok"] and c.get("qual")))   # one line per finding (K4 x2 -> 1)
    return {"sections": len(sched["sections"]), "checks": len(ck), "rfis": [c["text"] for c in ck if not c["ok"]],
            "quals": quals,
            "basis": makers}


if __name__ == "__main__":
    import takeoff_run as TR
    ap = argparse.ArgumentParser(description="Div 07 spec reader + spec-vs-drawing checks")
    ap.add_argument("pdfs", nargs="+"); ap.add_argument("--out", required=True); ap.add_argument("--takeoff")
    ap.add_argument("--slug", default="JOB")
    a = ap.parse_args()
    pages, order = TR.index(a.pdfs)
    systems = {}
    if a.takeoff:
        T = json.loads(Path(a.takeoff).read_text())
        for s in T.get("sections", []):
            v = s.get("system_key") or s.get("system")
            systems[s["name"]] = v.get("value") if isinstance(v, dict) else v
    print(json.dumps(run(TR.Doc(pages), order, systems, a.out, a.slug), indent=1))
