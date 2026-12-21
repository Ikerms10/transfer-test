#!/usr/bin/env python3
"""
======================================================================================================
For a job that arrives as blueprints only, there is no hand-written project.py with BID / PM text. This module writes
that text from the single data source (takeoff.json + the JOB built from it), so nobody types a number:

    from autobid import auto_bid_pm
    BID, PM = auto_bid_pm(TAKEOFF, JOB, slug)

Every quantity in the wording is formatted from JOB / takeoff values. Anything the drawings do not say (owner, address,
GC, bid date, warranty term when it is an RFI, unit prices, credentials) is a visible [ITEM TBD] placeholder, so the bid
is a TEMPLATE (never send-ready) until Company fills them. Layout keys mirror projects/SAMPLE/project.py; the bid template
and house design are untouched.
"""
import html as _html
import datetime
import html, re

from proposal_template import STANDARD_CREDENTIALS, credentials

# client-facing wording: never "seed" / "calibrat" on a bid (content QA). The PM summary carries the seed warning.
TEMPLATE_NOTE = ("TEMPLATE &mdash; generated from the drawings; not send-ready until Company confirms pricing and fills "
                 "every bracketed item.")
SYS_TEXT = {  # engine system key -> plain-language description (no numbers that are not in the key itself)
    "TPO-60-FA": "60-mil TPO, fully adhered", "TPO-60-MF": "60-mil TPO, mechanically fastened",
    "TPO-80-FA": "80-mil TPO, fully adhered", "PVC-60-MF": "60-mil PVC, mechanically fastened",
    "PVC-60-FA": "60-mil PVC, fully adhered", "EPDM-60-FA": "60-mil EPDM, fully adhered",
    "SBS-2PLY": "3-ply SBS modified bitumen (base, interply, cap)", "BUR-4PLY": "4-ply built-up roof", "SILICONE": "silicone coating",
    "SSMR-24GA": "24-ga standing seam metal roof", "SSMR-24GA-SA": "24-ga standing seam metal roof over SA high-temp underlayment",
    "SHINGLE-ARCH": "architectural shingles", "TILE-CONCRETE": "concrete roof tile", "ACRYLIC": "acrylic coating",
}
TEAROFF_TXT = {"singleply": "single-ply roof", "bur_gravel": "built-up gravel roof", "modbit": "modified bitumen roof",
               "shingle": "shingle roof", "tile": "tile roof"}   # 1.27: scope wording for estimator TEAROFF keys
SYS_SHORT = [  # v1.17c: client-facing project-type line (never engine keys on a client document)
    ("SSMR", "Standing-Seam Metal"), ("SBS", "SBS Modified Bitumen"), ("TPO", "TPO Single-Ply"), ("PVC", "PVC Single-Ply"),
    ("EPDM", "EPDM Single-Ply"), ("BUR", "Built-Up Roofing"), ("SILICONE", "Silicone Roof Coating"),
    ("ACRYLIC", "Acrylic Roof Coating"), ("SHINGLE", "Architectural Shingle"), ("TILE", "Concrete Tile")]


def proj_type(systems):
    out = []
    for k in systems:
        t = next((v for p, v in SYS_SHORT if str(k).upper().startswith(p)), None)
        if t and t not in out:
            out.append(t)
    return " &amp; ".join(out) + " Roofing" if out else "Commercial Roofing"


ITEM_TXT = [("drain", "drains", "ea"), ("curb", "curbs", "ea"), ("pipe", "pipes", "ea"), ("scupper", "scuppers", "ea"),
            ("edge_lf", "LF edge metal", "lf"), ("coping_lf", "LF coping", "lf"), ("gutter_lf", "LF gutter", "lf"),
            ("wall_flash_lf", "LF wall flashing", "lf"), ("head_wall_lf", "LF head-wall trim", "lf"),   # v1.17
            ("walkway_sf", "SF walkway pads", "sf")]


def _v(d, k):
    x = d.get(k)
    return x.get("value") if isinstance(x, dict) else x


def _n(x):
    return f"{x:,.0f}" if abs(x - round(x)) < 0.05 else f"{x:,.1f}"


def _sheets(sec):
    """Drawing sheets this section was read from: the area source first, sheet numbers only (spec sections such as
    "07 52 00-2" stay out of the PM reference column - they used to be read as quantities)."""
    import verify_bid as VB
    out = []
    for k in ["plan_sf"] + [k for k in sec if k != "plan_sf"]:
        v = sec.get(k)
        for src in (v.get("sources", []) if isinstance(v, dict) else []):
            sh = src.get("sheet")
            if sh and src.get("bbox") and VB.SHEET_RX.fullmatch(sh) and sh not in out:
                out.append(sh)
    return ", ".join(out[:3])


def pm_rows(T, JOB):
    """PM takeoff rows from the JOB (what was priced) + sheet refs from the takeoff sources."""
    from roofing_estimator import pitch_factor
    tsec = {s["name"]: s for s in T["sections"]}
    rows = []
    for s in JOB["sections"]:
        sq = s["plan_sf"] * pitch_factor(s.get("slope", 0.25)) / 100
        bits = [f"{_n(s[k])} {t}" for k, t, _ in ITEM_TXT if s.get(k)]
        rows.append((s["name"], s["system"], f"{s['plan_sf']:,.0f}", f"{sq:.1f}",
                     " &bull; ".join(bits) or "no details drawn (RFI)", _sheets(tsec.get(s["name"], {}))))
    return rows


def _short(t, n=105):
    """Clarification line for the CLIENT bid (v2.2: never a sentence cut mid-word with an ellipsis).
    Full RFI text stays on the PM summary / takeoff report. Order of preference:
    1. whole text if it fits; 2. subject clause + the clause that says what is NOT priced;
    3. subject clause + ' (details per RFI)'; 4. word-boundary cut + ' (details per RFI)'."""
    if len(t) <= n:
        return t
    tail = " (details per RFI)"
    segs = [x.strip() for x in re.split(r" - |; ", t) if x.strip()]
    first = segs[0] if segs else t
    np_ = next((x for x in segs[1:] if "not priced" in x.lower()), None)
    if np_:
        c = f"{first} - {np_}"
        if len(c) <= n:
            return c
        c = f"{first} - {np_[np_.lower().index('not priced'):]}"
        if len(c) > n:
            c = f"{first} - NOT priced"
        if len(c) <= n:
            return c
    if 25 <= len(first) <= n - len(tail):
        return first.rstrip(",;:-") + tail
    c = t[:n - len(tail)].rsplit(" ", 1)[0]
    if c.count("(") > c.count(")"):   # never leave an open bracket
        c = c[:c.rfind("(")]
    return c.rstrip(",;:-( ") + tail


def _fact(T, key):
    f = (T.get("facts") or {}).get(key) or []
    return f[0]["value"] if f else None


def auto_bid_pm(T, JOB, slug, proposal_no=None, issue_date=None, practice=False):
    today = datetime.date.today()
    issue_date = issue_date or today.strftime("%B %-d, %Y")
    proposal_no = proposal_no or f"EST-{today:%Y-%m%d}-{re.sub(r'[^A-Z0-9]', '', slug.upper())[:6]}"
    secs = JOB["sections"]
    tot_sf = sum(s["plan_sf"] for s in secs)
    systems = sorted({s["system"] for s in secs})
    _t = list(dict.fromkeys(sys_text(s).replace(" (assumed)", "") for s in secs))   # v1.15: drop a description another one already contains (v2.2b: job summary without the per-roof "(assumed)")
    sys_txt = " + ".join(t for t in _t if not any(t != u and u.startswith(t) for u in _t))
    jv = T.get("job", {})
    wind, risk = _v(jv, "wind_vult_mph"), _v(jv, "risk_category")
    nwarr = JOB.get("warranty_years") if "warranty_years" in (T.get("estimator_inputs") or {}) else None
    warr_txt = f"{nwarr}-year" if nwarr else "[NDL WARRANTY TERM TBD &mdash; RFI]"
    ds_lf = JOB.get("downspout_lf")
    county = JOB.get("county")
    BF = {k: v["value"] for k, v in (T.get("bid_facts") or {}).items()}   # v1.24: sourced client/site/terms facts
    esc = lambda x: html.escape(str(x))
    # ---- scope bullets, one per roof + job-wide items (every number from JOB)
    scope = []
    for s in secs:
        tsec = next((x for x in T["sections"] if x["name"] == s["name"]), {})
        ins = _v(tsec, "insulation"); deck = _v(tsec, "deck")
        det = [f"{_n(s[k])} {t}" for k, t, _ in ITEM_TXT if s.get(k)]
        parts = [f"<b>{s['name']}</b> (~{s['plan_sf']:,.0f} SF plan):"]
        to = s.get("tearoff") or "none"
        if to != "none":   # 1.27: the SOV bills Tear-Off & Disposal - the scope must say the bid includes it
            nl = int(s.get("tearoff_layers") or 1)
            parts.append(f"remove existing {TEAROFF_TXT.get(to, to)} ({nl} layer{'s' if nl > 1 else ''}) to the deck "
                         "and dispose; install")
        parts.append(sys_text(s))
        if s.get("lwic"):
            parts.append("over LWIC + EPS insulating concrete base (specialty subcontract)")
        if ins and not s.get("lwic"):
            parts.append(f"over {ins}")
        if deck:
            parts.append(f"on {deck}")
        scope.append(" ".join(parts) + (f"; {', '.join(det)}." if det else "."))
    if ds_lf:
        scope.append(f"<b>Downspouts:</b> {_v(jv, 'downspouts')} ea, ~{_n(ds_lf)} LF (heights to field-verify).")
    scope.append(f"<b>Closeout:</b> daily cleanup, manufacturer final inspection, {warr_txt} NDL warranty, photo report.")
    rfis = T.get("rfis", [])
    clar = [TEMPLATE_NOTE, "All quantities from the drawings &mdash; field-verify before ordering."]
    # v1.13: every item the drawings show but the price leaves out is named on the bid (NOT priced first), then the rest
    np_ = [r for r in rfis if "not priced" in r.lower()]
    # v1.14 autofix layout knobs (bid page 2 overflow): fewer / shorter general RFI lines on the bid - all stay on the PM
    cap, nch = int(T.get("bid_rfi_cap", 3)), int(T.get("bid_clar_chars", 92))   
    # 2.5: spec-vs-drawing findings rank right after the not-priced items and share the same cap (autofix shrinks the
    # cap when page 2 overflows); every one of them stays in full on the PM RFI log. A qualification already asked by a
    # takeoff RFI (same subject) is not repeated.
    quals = [q[5:] for q in (T.get("spec_check") or {}).get("quals", [])
             if not any(("warrant" in q.lower() and "warrant" in r.lower()) or ("insulation" in q.lower() and "R-" in r)
                        for r in rfis)]
    order = np_ + quals + [r for r in rfis if r not in np_]
    clar += [f"RFI: {_short(re.sub(r'&', '&amp;', r), nch)}" for r in order[:max(cap, len(np_))]]
    for q in T.get("autofix_rfis", []):   # v1.14 autofix: a quantity the second reading disputes -> named RFI on the bid
        clar.append(f"Quantity RFI &mdash; {html.escape(q['label'])}: {html.escape(q['text'])}")
    if county:
        clar.append(f"Sales tax included at {county} County rate.")
    mats = [("System", sys_txt)]
    ins_by = {}   # v1.13: one Insulation row (sections with the same insulation grouped) - keeps page 2 inside the footer
    for s in secs:
        tsec = next((x for x in T["sections"] if x["name"] == s["name"]), {})
        if _v(tsec, "insulation"):
            ins_by.setdefault(_v(tsec, "insulation"), []).append(s["name"].split(" ")[0] if len(secs) > 2 else s["name"])
    if ins_by:
        mats.append(("Insulation", "; ".join((f"{'/'.join(n)}: " if len(secs) > 1 else "") + i for i, n in ins_by.items())))
    if wind:
        mats.append(("Wind Design", f"Vult {wind} mph" + (f", Risk Category {risk}" if risk else "")
                     + " (zone widths per RFI)"))
    mats.append(("Warranty", f"{warr_txt} manufacturer NDL + Company workmanship warranty"))
    if practice:   # v1.14: PRACTICE run - the title and proposal no. carry the mark onto every document
        proposal_no = "PRACTICE-" + proposal_no
        clar.insert(0, "PRACTICE RUN &mdash; not a bid; prepared to review the full document set before Company pricing.")
    BID = {
        "title": ("PRACTICE &mdash; " if practice else "") + (html.escape(T["name"]) if T.get("name") else "Commercial Roofing Proposal"),
        "client_name": esc(BF["client_name"]) if "client_name" in BF else "[OWNER / GC NAME TBD]",
        "client_addr": esc(BF["client_addr"]) if "client_addr" in BF else "[CLIENT ADDRESS TBD]",
        "site": f"{_html.escape(T.get('name') or slug)} &mdash; "
                + (esc(BF["site_address"]) if "site_address" in BF else "[SITE ADDRESS TBD]"),
        "proj_type": proj_type(systems),
        "start": "Upon award &amp; permit issuance",
        "proposal_no": proposal_no, "issue_date": issue_date,
        "pay_summary": "Payment terms " + (esc(BF["payment_terms"]) if "payment_terms" in BF else "[PAYMENT TERMS TBD]"),
        "pills": ["Florida Certified Roofing Contractor", "Commercial Roofing &amp; Sheet Metal", "Manufacturer NDL Warranty"],
        "blurb": (f"This proposal covers <b>{len(secs)} roof area{'s' if len(secs) > 1 else ''} (~{tot_sf:,.0f} SF plan)</b>: "
                  f"{sys_txt}, per the drawings. {TEMPLATE_NOTE}"),
        "scope": scope,
        "excluded": ["Deck replacement (see unit price)", "Asbestos testing or abatement",
                     "RTU reconnect; curbs, stands &amp; drain bodies", "Electrical &amp; plumbing work",
                     "Lightning protection R&amp;R", "Structural work; sheathing, EIFS, non-roof metal",
                     "Interior protection; FM Global; Textura fees",
                     "Payment &amp; performance bond (priced separately if required)"],
        "clarifications": clar,
        "materials": mats,
        "optionals": [("Deck replacement", "Remove &amp; replace deteriorated deck", "[Company UNIT PRICE TBD]/SF"),
                      ("Additional pipe flashing", "Each, beyond the drawings", "[Company UNIT PRICE TBD]/ea"),
                      ("Additional mobilization", "Each, beyond the one in the base bid", "[Company UNIT PRICE TBD]/ea")],
        "optionals_note": "Unit prices apply only to verified quantities, documented with photos before work proceeds.",
        "optionals_page": 3,
        "process": [
            ("Pre-Construction &amp; Permitting", "Submittals, wind design, permit, manufacturer pre-job meeting, staging plan."),
            ("Substrate &amp; Insulation", "Deck inspected and documented; insulation / base installed per the approved assembly."),
            ("Roof System", "Membrane or panels installed per manufacturer requirements; seams and attachment inspected daily."),
            ("Flashing, Sheet Metal &amp; Closeout", "Details and metal, punch walk, manufacturer inspection, warranty issuance."),
        ],
        "process_page_break": True,
        "pay_note": "SOV values are all-inclusive. TEMPLATE &mdash; not a final bid until Company confirms pricing.",
        "warranty": [("Manufacturer NDL", f"{warr_txt} No-Dollar-Limit warranty issued after passing final inspection."),
                     *credentials()],   # 1.31: sourced company facts fill the [TBD]s
    }
    facts = [("Deliverable", "B &mdash; GC sub bid (TEMPLATE)"), ("Source", f"takeoff_run.py &bull; {len(T.get('files', []))} files"),
             ("System", " + ".join(systems)), ("Warranty", warr_txt + " NDL")]
    if wind:
        facts.append(("Wind", f"Vult {wind} mph" + (f" &bull; Risk Cat. {risk}" if risk else "")))
    if county:
        facts.append(("County / tax", f"{county} County"))
    facts.append(("Takeoff run", f"takeoff_run.py &bull; {T['source_check']['values']} values, every one sourced to sheet/page/position"))
    PM = {
        "pages": 3, "status": ("PRACTICE &mdash; " if practice else "") + "TEMPLATE &mdash; generated from drawings; open items bracketed",
        "facts": facts, "takeoff": pm_rows(T, JOB),
        "milestones": [("Bid submitted", esc(BF["bid_date"]) if "bid_date" in BF else "[BID DATE TBD]", "Estimator"), ("RFI responses", "Before bid", "Architect"),
                       ("Award (PO / NTP)", "TBD", "GC / Owner"), ("Submittals + FL approval", "Award + 5 days", "PM"),
                       ("Permit issued", "Award + 2&ndash;3 wks", "PM"), ("Mfr inspection / warranty", "Completion + 2 wks", "PM")],
        "submittals": [("Proposal PDF (this bid)", "ok"), ("COI meeting owner limits", "open"),
                       ("License copies LICENSE-NO-1 / LICENSE-NO-2", "open"), ("Manufacturer literature + FL Product Approval", "open")],
        "compliance": [("FL contractor license on bid", "Printed on every page footer (Fla. Stat. &sect;489.119)", "ok"),
                       ("Product approval", "Florida Product Approval for each assembly", "open"),
                       ("Insurance", "Confirm owner COI limits vs. Company policy", "open")],
        "rfi_log": [html.escape(r) for r in rfis]   # v2.2: every RFI, full text (PM page 4)
                   + [html.escape("Spec vs drawings: " + r) for r in (T.get("spec_check") or {}).get("rfis", [])]   # 2.4
                   + [html.escape("Area check: " + x["rfi"]) for x in (T.get("coverage") or {}).get("two_method", [])
                      if x.get("rfi")]   # 2.5 two-method area
                   + [html.escape("Details vs plan: " + r) for r in (T.get("detail_check") or {}).get("rfis", [])]   # 2.5
                   + [html.escape("Wind / approvals: " + r) for r in (T.get("wind_check") or {}).get("rfis", [])],   # 2.5
        "risks": [(_short(re.sub(r"&", "&amp;", r), 110), "RFI", "open") for r in rfis[:6]] + [("Rates not on Company data yet (see Justification)", "Confirm with Company / supplier quote", "risk")],
        "procurement_notes": ["Material quantities: see Material List; supplier prices: see Supplier RFQ"],
        "contacts": [("Owner / GC rep", esc(BF["gc_contact"]) if "gc_contact" in BF else "[CONTACT TBD]",
                      esc(BF["client_name"]) if "client_name" in BF else "TBD"),
                     ("Company estimator", esc(BF["estimator"]) if "estimator" in BF else "TBD", "info@example.com"),
                     ("Company PM", "TBD", "(000) 000-0000")],
    }
    return BID, PM


def payments_fn(P, terms=None):
    t = html.escape(str(terms)) if terms else "[PAYMENT TERMS TBD]"
    t = t[0].upper() + t[1:]
    return [("Mobilization", t, "Per Company terms"),
            ("Progress billing", "Per SOV % complete", t),
            ("Final", "Balance", "Upon warranty issuance")]


def make_payments_fn(T):
    """v1.24: payment rows use the sourced payment terms (bid_facts.json) when there are any."""
    terms = ((T.get("bid_facts") or {}).get("payment_terms") or {}).get("value")
    return lambda P: payments_fn(P, terms)


def sys_text(s):
    """1.28: the roof's own assembly wording (SBS over polyiso + cover board = 2 plies, no base sheet - as priced)."""
    import roofing_estimator as E
    if E.sbs_no_base(s):
        return "2-ply SBS modified bitumen (interply, cap) torched to the cover board"
    try:   # v2.2b: say what is priced - an assumed default underlayment is in the price, so it is in the words too
        k = E.system_key(s["system"])
        ul = s.get("underlayment") or E.UNDERLAYMENT_DEFAULT.get(k)
        if ul and ul != "none" and k in E.UNDERLAYMENT_ASSUMED and not s.get("underlayment"):
            return SYS_TEXT.get(k, k) + f" over {E.UNDERLAYMENTS[ul][2]} (assumed)"
        return SYS_TEXT.get(s["system"], SYS_TEXT.get(k, s["system"]))
    except Exception:
        return SYS_TEXT.get(s["system"], s["system"])


def _plain_sys(k):
    t = sys_text(k) if isinstance(k, dict) else SYS_TEXT.get(k, k)
    return t[0].upper() + t[1:]


def roof_overview(T, JOB, est, plans=(), out_dir=None):
    """v1.20 bid page 3 (Gaizka, the owner 2026-12-10 'page 3 feels empty'): roof plan key + design basis + price by roof area.
    Every number is the engine's: by_section() allocates the bid to roofs (sums to the base bid exactly);
    design basis = values read off the documents (takeoff facts), each with its sheet. Nothing typed."""
    import roofing_estimator as E
    secs = {s["name"]: s for s in JOB["sections"]}
    alloc = E.by_section(est, JOB)
    areas, fam = [], {}
    for n, _sq, amt in alloc:
        s = secs[n]
        areas.append((html.escape(n), _plain_sys(s), f'{s["plan_sf"]:,.0f}',
                      f'${amt / s["plan_sf"]:,.2f}' if s["plan_sf"] else "-", f"${amt:,.0f}"))
        f = "Standing-seam metal roofing" if E.scope_of(s["system"]) == "metal" else next(
            (v[:4] + v[4:].lower() + " roofing" for p, v in SYS_SHORT if s["system"].upper().startswith(p)), "Roofing")
        fam[f] = fam.get(f, 0) + amt
    subs = [(f"Subtotal &mdash; {k}", f"${v:,.0f}") for k, v in fam.items()] if len(fam) > 1 else []
    F = T.get("facts") or {}
    jv = T.get("job") or {}
    first = lambda k: (F.get(k) or [{}])[0]
    ref = lambda x: ("spec " if re.match(r"\d\d \d\d \d\d", str(x or "")) else "sheet ") + str(x)   # 1.27: drawing sheet vs spec section
    basis = []
    if first("fbc").get("value"):
        basis.append(("Building code", html.escape(first("fbc")["value"]), f'sheet {first("fbc").get("sheet")}'))
    w, r = _v(jv, "wind_vult_mph"), _v(jv, "risk_category")
    if w:
        ws = (jv["wind_vult_mph"].get("sources") or [{}])[0].get("sheet", "")
        basis.append(("Wind design", f"V<sub>ult</sub> {w} mph" + (f", Risk Category {r}" if r else ""), f"sheet {ws}"))
    if first("fl_approval").get("value"):
        basis.append(("Product approval", "Florida Product Approval, every assembly", ref(first("fl_approval").get("sheet"))))
    fm = [x.get("value") for x in (F.get("fm_ul") or [])]
    if fm:
        u = []
        for x in fm:
            x = "FM Global" if x.replace(" ", "").upper() == "FMGLOBAL" else x
            if x not in u:
                u.append(x)
        basis.append(("Uplift testing", html.escape(" / ".join(u[:3])), ref((F.get("fm_ul") or [{}])[0].get("sheet"))))
    basis.append(("Roof area", f'{sum(s["plan_sf"] for s in JOB["sections"]):,.0f} SF plan &middot; {len(JOB["sections"])} roofs',
                  "measured from the drawings"))
    o = {"areas": areas, "subtotals": subs, "total": f'${est["price"]:,.0f}', "basis": basis,
         "basis_title": "Design basis &mdash; from the drawings",
         "note": ("Each roof carries its own materials and labor plus a share of its scope&rsquo;s job costs; the roofs "
                  "add up to the base bid."
                  if len({E.scope_of(x["system"]) for x in JOB["sections"]}) > 1 else
                  "Each roof carries its own materials and labor plus a pro-rata share of job-wide costs; the roofs add up "
                  "to the base bid.")}
    if plans and out_dir:
        try:
            import base64, roof_key as RK
            from pathlib import Path as _P
            _P(out_dir).mkdir(parents=True, exist_ok=True)
            png = _P(out_dir) / ".roof-key.png"
            k = RK.make(T, list(plans), str(png), is_metal=lambda s: E.scope_of(secs.get(s["name"], {}).get("system", "")) == "metal")
            if k:
                o["img"] = "data:image/png;base64," + base64.b64encode(png.read_bytes()).decode()
                cap = (f'Roof plan{"s" if len(k.get("sheets") or [1]) > 1 else ""}, sheet{"s" if len(k.get("sheets") or [1]) > 1 else ""} {k["sheet"]}: roofs as measured and priced '
                       '(<b style="color:#1F4E79">blue</b> = standing-seam metal, <b style="color:#b08a00">gold</b> = membrane).')
                if k.get("mode") == "tags":   # 1.31a: scanned sheet / printed tags - mark the tag each area was read from
                    cap = (f'Roof plan, sheet {k["sheet"]}: each roof&rsquo;s printed area tag, as read and priced '
                           '(<b style="color:#1F4E79">blue</b> = standing-seam metal, <b style="color:#b08a00">gold</b> = membrane); '
                           'outlines are not measurable on a scanned sheet, so areas are the printed values.')
                if k["not_drawn"]:
                    cap += " Not outlined on the roof plan (area from the schedules): " + ", ".join(html.escape(x) for x in k["not_drawn"]) + "."
                o["caption"] = cap
                png.unlink(missing_ok=True)
        except Exception as ex:   # the key is a picture - never block a bid on it
            o["caption_error"] = f"{type(ex).__name__}: {ex}"
    return o
