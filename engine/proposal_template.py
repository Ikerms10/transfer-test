#!/usr/bin/env python3
"""
==================================================================================
Ported from the the integrator proposal engine. Same architecture, same data-dict contract,
same QA discipline — re-skinned for Example Roofing and extended for commercial roofing:

  * BRAND dict  — every company-specific string/color lives in ONE place (top of file).
  * sov         — native Schedule of Values on page 3 (commercial default). No manual CSS swap.
  * clarifications — neutral "Qualifications & Clarifications" panel under Not Included.
  * License numbers ARE printed (Florida §489.119 requires the certificate/registration
    number on offers, bids and advertising). Do not remove them.

Call build_proposal(data, out_path, logo_path). Change ONLY the data dict per job.
Change the BRAND dict ONLY when the company's brand facts change (logo colors, phones, licenses).

PAGE 1  Cover - dark band, logo card (left) + company block (right), accent rule; title +
        subtitle; outlined credential pills; Prepared For / Project Details cards; blurb;
        gradient total-price band above the footer.
PAGE 2  Header. Scope of Work (bullets) + red Not Included panel + optional grey
        Qualifications panel; Roof System & Specifications sheet; optional Alternates table.
PAGE 3  Header. Process (numbered steps); Investment (payment table OR Schedule of Values);
        Warranty & Provisions; How to Accept This Quote.  process_page_break -> 4 pages.
"""
from est_paths import EST_DATA  # noqa: E402  (repo: private data root, env EST_DATA_DIR)
import base64, json
from pathlib import Path
from playwright.sync_api import sync_playwright


def ensure_fonts():
    """House font (Inter). On a fresh container install the bundled copy from brand/fonts into ~/.fonts."""
    import os, shutil, subprocess
    if Path("/usr/share/fonts/opentype/inter/Inter-Regular.otf").exists() or (Path.home()/".fonts/Inter-Regular.otf").exists():
        return True
    here = Path(__file__).resolve().parent
    for src in (here.parent/"brand"/"fonts", Path(EST_DATA + "/est-engine/brand/fonts")):
        if (src/"Inter-Regular.otf").exists():
            dst = Path.home()/".fonts"; dst.mkdir(exist_ok=True)
            for f in src.glob("*.otf"):
                shutil.copy(f, dst/f.name)
            subprocess.run(["fc-cache", "-f", str(dst)], capture_output=True)
            return True
    return False


ensure_fonts()

# ============================================================================
# BRAND — the ONLY company-specific block. Items marked CONFIRM must be verified
# with Company before the first client-facing send (see CALIBRATION-LOG.md).
# ============================================================================
BRAND = {
    "name_line1": "EXAMPLE ROOFING",
    "name_line2": "Co.",
    "strip": "Florida Certified Roofing Contractor &nbsp;&bull;&nbsp; LICENSE-NO-1 &nbsp;&bull;&nbsp; LICENSE-NO-2",  
    "web_phone": "example.com &nbsp;&bull;&nbsp; (000) 000-0000",
    "licenses": "FL Lic. LICENSE-NO-1 &nbsp;&bull;&nbsp; LICENSE-NO-2",   # CONFIRM qualifier/holder
    "footer": ("Example Roofing Co. &nbsp;&bull;&nbsp; (000) 000-0000 "
               "&nbsp;&bull;&nbsp; info@example.com &nbsp;&bull;&nbsp; "
               "FL Lic. LICENSE-NO-1 / LICENSE-NO-2"),
    "process_title_default": "The Example Roofing Process",
    "price_sub_default": "Includes all labor, materials, equipment, permitting, and disposal",
    "price_tag_default": "base bid",
    "dark": "#14304d",     # band, headers, totals   (deep logo blue)
    "accent": "#1f4e79",   # rules, bullets, pills   (logo blue #1F4E79)
    "hilite": "#e0a526",   # gold rule / accents     (logo yellow #E0A526)
    "band1": "#12304f", "band2": "#1f4e79", "price1": "#14304d", "price2": "#1f4e79",
}

# visible bracketed placeholders instead of being left out. build_project lists every open placeholder on the PM
# summary and fails a SEND_READY build while any remain. Replace each token only with a Company-confirmed fact.
STANDARD_CREDENTIALS = [
    ("Workmanship", "[WORKMANSHIP WARRANTY TERM TBD] workmanship warranty."),   
    ("Insurance", "General liability, workers&#39; compensation and auto coverage: [INSURANCE CARRIER &amp; LIMITS TBD]."),
    ("Experience", "[YEARS IN BUSINESS TBD] years in business &bull; reference projects: [REFERENCE PROJECTS TBD]."),
    ("Manufacturer status", "[MANUFACTURER CERTIFICATION TBD]."),
    ("Licensed", "Florida Certified Roofing Contractor LICENSE-NO-1 / LICENSE-NO-2."),
]

# Only these tokens can be filled; a value without a written source is refused and the [TBD] stays on the bid.
FACT_TOKENS = ["[INSURANCE CARRIER &amp; LIMITS TBD]", "[YEARS IN BUSINESS TBD]", "[REFERENCE PROJECTS TBD]",
               "[MANUFACTURER CERTIFICATION TBD]"]
FACTS_FILE = __import__("est_paths").company_dir() / "company_facts.json"   # 2.3: EST_COMPANY_DIR or engine/calibration


def company_facts(path=None):
    """{token: (value, source)} for every sourced company fact; refusals as a list of (token, why)."""
    f = Path(path or FACTS_FILE)
    ok, bad = {}, []
    if not f.exists():
        return ok, bad
    for x in json.loads(f.read_text() or "[]"):
        t, v, src = x.get("token"), str(x.get("value") or "").strip(), str(x.get("source") or "").strip()
        if t not in FACT_TOKENS:
            bad.append((t, "unknown token"))
        elif not v or "TBD" in v:
            continue
        elif len(src) < 8 or "TBD" in src:
            bad.append((t, "no written source - stays [TBD]"))
        elif path is None and src.upper().startswith("TEST"):   # test facts never reach a real bid
            bad.append((t, "TEST source - not used on a bid"))
        else:
            ok[t] = (v, src)
    return ok, bad


def credentials(path=None):
    """STANDARD_CREDENTIALS with every sourced company fact filled in (escaped), the rest left as [TBD]."""
    import html as _h
    ok, _ = company_facts(path)
    out = []
    for lab, txt in STANDARD_CREDENTIALS:
        for t, (v, _src) in ok.items():
            txt = txt.replace(t, _h.escape(v))
        out.append((lab, txt))
    return out

C = {
    "band1": BRAND["band1"], "band2": BRAND["band2"],
    "price1": BRAND["price1"], "price2": BRAND["price2"],
    "navy": BRAND["dark"], "gold": BRAND["hilite"], "sky": BRAND["accent"],
    "ink": "#0b1340", "body": "#4a5268", "muted": "#8890a6",
    "card": "#f5f6fa", "line": "#e3e6ef",
    "red_bg": "#fdf1f0", "red_bd": "#f3d6d1", "red_h": "#a23b32", "red_t": "#9a473e",
    "q_bg": "#f7f8fc", "q_bd": "#e3e6ef",
    "pill_bd": "#b9c3ee",
    "acc_bg": "#f7f8fd", "acc_bd": "#dfe3f3",
}
FOOT = BRAND["footer"]

DEFAULT_ACCEPT = (
    "This is a price quote &mdash; <b>not a contract to sign</b>. To award this work, issue a written "
    "<b>purchase order, subcontract, or notice to proceed</b> referencing the proposal number above, and "
    "we will schedule mobilization and submit for permit. Pricing is valid for <b>90 days</b> from the "
    "date above; due to material price escalation, pricing is reviewed quarterly after that window."
)


def _logo_uri(path):
    return "data:image/png;base64," + base64.b64encode(Path(path).read_bytes()).decode()


def _pills(items):
    return "".join(f'<span class="pill">{i}</span>' for i in items)


def _bullets(items):
    return "".join(f"<li>{i}</li>" for i in items)


def _excl(items):
    return "".join(f'<div class="x">{i}</div>' for i in items)


def _qual(items):
    return "".join(f'<div class="q">{i}</div>' for i in items)


def _matrows(rows):
    return "".join(f'<tr><td class="ml">{a}</td><td class="mv">{b}</td></tr>' for a, b in rows)


def _steps(steps):
    out = ""
    for n, (t, desc) in enumerate(steps, 1):
        out += (f'<div class="step"><div class="circ">{n}</div>'
                f'<div class="sb"><div class="st">{t}</div>'
                f'<div class="sd">{desc}</div></div></div>')
    return out


def _steps_row(steps):
    """v1.20: compact 4-across process strip (used when the roof overview shares the page)."""
    return '<div class="srow">' + "".join(
        f'<div class="sc"><div class="circ">{n}</div><div class="st">{t}</div><div class="sd">{desc}</div></div>'
        for n, (t, desc) in enumerate(steps, 1)) + '</div>'


def _timeline(items):
    """v2.2 project timeline strip (bid page 4): (phase, duration, detail) per step, engine schedule numbers only."""
    return '<div class="srow tl">' + "".join(
        f'<div class="sc"><div class="st"><span class="tn">{n}</span>{t}</div><div class="tw">{w}</div><div class="sd">{desc}</div></div>'
        for n, (t, w, desc) in enumerate(items, 1)) + '</div>'


def _roof_overview(o):
    """v1.20 roof overview: plan key (tinted priced roofs) + design basis + price by roof area (sums to the base bid).
    1.31a STANDING RULE (the owner 2026-12-11): every bid carries the roof plan pulled from the PDF blueprints here
    (roof_key.make: vector outlines, scanned-sheet tags, one panel per sheet). build_project fails QA if it errors."""
    img = (f'<div class="rk"><img src="{o["img"]}"><div class="cap">{o.get("caption", "")}</div></div>' if o.get("img") else "")
    basis = "".join(f'<tr><td class="bl">{a}</td><td class="bv">{b}<span class="br">{c}</span></td></tr>' for a, b, c in o.get("basis", []))
    db = (f'<div class="db"><h4>{o.get("basis_title", "Design basis")}</h4><table>{basis}</table></div>' if basis else "")
    rows = "".join(f'<tr><td class="an">{a}</td><td>{b}</td><td class="n">{c}</td><td class="n">{d}</td><td class="n b">{e}</td></tr>'
                   for a, b, c, d, e in o.get("areas", []))
    rows += "".join(f'<tr class="sub"><td colspan="4">{a}</td><td class="n b">{b}</td></tr>' for a, b in o.get("subtotals", []))
    rows += f'<tr class="tot"><td colspan="4">{o.get("total_label", "Total base bid")}</td><td class="n">{o["total"]}</td></tr>'
    return ('<div class="sec">' + _sec(o.get("title", "Roof Areas &amp; Price Breakdown")) +
            (f'<div class="rov">{img}{db}</div>' if (img or db) else "") +
            '<table class="area"><tr><th>Roof area</th><th>System</th><th class="n">Plan SF</th><th class="n">$ / SF</th>'
            f'<th class="n">Price</th></tr>{rows}</table>' +
            (f'<div class="optnote">{o["note"]}</div>' if o.get("note") else "") + '</div>')


def _payrows(rows):
    return "".join(
        f'<tr><td class="pl">{m}</td><td class="pa">{a}</td><td class="pd">{d}</td></tr>'
        for m, a, d in rows)


def _sovrows(rows):
    out = ""
    for r in rows:
        item, desc, amt = r[0], r[1], r[2]
        kind = r[3] if len(r) > 3 else ""
        cls = {"sub": ' class="sub"', "total": ' class="tot"'}.get(kind, "")
        out += f'<tr{cls}><td class="si">{item}</td><td class="sd2">{desc}</td><td class="sa">{amt}</td></tr>'
    return out


def _warr(items):
    return "".join(f'<li><b>{lead}</b> &mdash; {rest}</li>' for lead, rest in items)


def _glance(items):
    """v1.17c: 'at a glance' strip on the cover (label, value) - values come from the same data as the bid body."""
    if not items:
        return ""
    return '<div class="glance">' + "".join(f'<div class="g"><div class="gl">{a}</div><div class="gv">{b}</div></div>'
                                            for a, b in items) + '</div>'


def _header(d):
    return (f'<div class="phead"><img class="hlogo" src="{d["_logo"]}">'
            f'<div class="hr"><div class="hr1">{d["title"]}</div>'
            f'<div class="hr2">{d["client_name"]}</div></div></div><div class="hrule"></div>')


def _sec(title):
    return f'<div class="h2"><span class="sq"></span><h2>{title}</h2></div>'


def build_html(d):
    pills = _pills(d["pills"])
    _n = 4 if d.get("process_page_break") else 3
    pg = lambda i: f'{d["proposal_no"]} &nbsp;&middot;&nbsp; Page {i} of {_n}'

    clar_html = ""
    if d.get("clarifications"):
        clar_html = ('<div class="qual"><h4>Qualifications &amp; Clarifications</h4>'
                     '<div class="grid">' + _qual(d["clarifications"]) + '</div></div>')

    optionals_html = ""
    if d.get("optionals"):
        _orows = "".join(
            f'<tr><td class="ol">{l}</td><td class="od2">{dt}</td><td class="op">{pr}</td></tr>'
            for l, dt, pr in d["optionals"])
        _onote = d.get("optionals_note", "")
        optionals_html = (
            '<div class="sec">' + _sec(d.get("optionals_title", "Alternates &amp; Unit Prices")) +
            '<table class="opt"><tr><th>Item</th><th>Detail</th><th style="text-align:right">Price</th></tr>'
            + _orows + '</table>' + (f'<div class="optnote">{_onote}</div>' if _onote else "") + '</div>')

    _extra_html = ""
    if d.get("extra_process"):
        _extra_html = ('<div class="sec">' + _sec(d.get("extra_process_title", "")) +
                       _steps(d["extra_process"]) + '</div>')

    _tl_html = ('<div class="sec">' + _sec(d.get("timeline_title", "Project Timeline")) + _timeline(d["timeline"])
                + (f'<div class="optnote">{d["timeline_note"]}</div>' if d.get("timeline_note") else "") + '</div>'
                if d.get("timeline") else "")
    if d.get("timeline_page") == 3:   # v2.2: page 3 has room (no roof overview) -> timeline under the process
        _extra_html = _extra_html + _tl_html

    # ---- investment block: Schedule of Values (commercial default) or payment table ----
    if d.get("sov"):
        invest = (
            '<table class="sov"><tr><th style="width:44%">Item</th><th>Description</th>'
            '<th style="width:17%;text-align:right">Amount</th></tr>' + _sovrows(d["sov"]) + '</table>')
        if d.get("payments"):
            invest += ('<table class="pay" style="margin-top:10px"><tr><th style="width:34%">Billing</th>'
                       '<th style="width:20%">Amount</th><th>Terms</th></tr>' + _payrows(d["payments"]) + '</table>')
    else:
        invest = ('<table class="pay"><tr><th style="width:34%">Milestone</th>'
                  '<th style="width:20%">Amount</th><th>Due</th></tr>' + _payrows(d["payments"]) + '</table>')

    _paywarr = (
        '<div class="sec">' + _sec(d.get("invest_title", "Investment &amp; Payment Schedule")) +
        '<div class="totbar"><div class="t1">' + d.get("total_label", "TOTAL BASE BID") + '</div>'
        '<div class="t2">' + d["total_cents"] + '</div></div>' + invest +
        '<div class="note">' + d["pay_note"] + '</div></div>'
        + (_tl_html if d.get("timeline_page") != 3 else "") +
        '<div class="sec">' + _sec("Warranty &amp; Provisions") +
        '<ul class="warr">' + _warr(d["warranty"]) + '</ul>'
        '<div class="accept"><h4>' + d.get("accept_title", "How to Accept This Quote") + '</h4>'
        '<p>' + d.get("accept_body", DEFAULT_ACCEPT) + '</p></div></div>')

    _ov = _roof_overview(d["roof_overview"]) if d.get("roof_overview") else ""
    _proc_head = _ov + ('<div class="sec">' + _sec(d.get("process_title", BRAND["process_title_default"])) +
                        (_steps_row(d["process"]) if _ov else _steps(d["process"])) + '</div>')
    # optionals_page=3 moves the Alternates table under the process (use when page 2 is full)
    p2_optionals = optionals_html
    if d.get("optionals_page") == 3:
        _extra_html = _extra_html + optionals_html
        p2_optionals = ""
    if d.get("process_page_break"):
        _process_region = (
            _header(d) + _proc_head + _extra_html
            + '<div class="foot"><div>' + FOOT + '</div><div>' + pg(3) + '</div></div></div>'
            + '<div class="page">' + _header(d) + _paywarr
            + '<div class="foot"><div>' + FOOT + '</div><div>' + pg(4) + '</div></div>')
    else:
        _process_region = (_header(d) + _proc_head + _extra_html + _paywarr
                           + '<div class="foot"><div>' + FOOT + '</div><div>' + pg(3) + '</div></div>')

    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@page {{ size: Letter; margin:0; }}
* {{ margin:0; padding:0; box-sizing:border-box; }}
html,body {{ font-family:'Inter','Helvetica Neue',Arial,sans-serif; color:{C['ink']}; font-feature-settings:"tnum" 1, "cv11" 1;
  -webkit-print-color-adjust:exact; print-color-adjust:exact; -webkit-font-smoothing:antialiased; }}
.page {{ width:8.5in; height:11in; position:relative; overflow:hidden; background:#fff; page-break-after:always; }}
.page:last-child {{ page-break-after:auto; }}
.pad {{ padding:0 0.7in; }}
/* ---- cover ---- */
.band {{ height:2.95in; position:relative; padding:0.5in 0.7in 0; display:flex; justify-content:space-between; align-items:flex-start;
  background:
    repeating-linear-gradient(135deg, rgba(255,255,255,.035) 0 1px, transparent 1px 22px),
    radial-gradient(120% 140% at 100% 0%, {C['band2']} 0%, {C['band1']} 55%, #070d33 100%); }}
.band:after {{ content:""; position:absolute; left:0.7in; right:0.7in; bottom:0; height:3px; background:{C['gold']}; }}
.logocard {{ width:1.95in; height:1.62in; background:#fff; border-radius:4px; box-shadow:0 18px 40px rgba(3,8,40,.45);
  padding:14px 16px 0; display:flex; flex-direction:column; align-items:center; }}
.logocard img {{ width:100%; height:1.22in; object-fit:contain; }}
.logocard .grule {{ width:46%; height:2px; background:{C['gold']}; margin-top:7px; }}
.cohead {{ text-align:right; color:#fff; padding-top:4px; }}
.cohead .c1 {{ font-family:'Inter Display','Inter',sans-serif; font-size:19px; font-weight:700; letter-spacing:0.6px; }}
.cohead .c2 {{ font-size:11.5px; font-weight:400; color:#cfd6f5; margin-top:4px; letter-spacing:.6px; }}
.cohead .c3 {{ font-size:8.8px; color:#aeb8e6; margin-top:18px; line-height:1.85; letter-spacing:.3px; }}
.cohead .c4 {{ display:none; }}
.eyebrow {{ margin-top:26px; font-size:8.5px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase; color:{C['sky']}; }}
h1.title {{ font-family:'Inter Display','Inter',sans-serif; font-size:32px; font-weight:700; color:{C['navy']};
  letter-spacing:-.8px; margin:6px 0 0; line-height:1.1; }}
.sub {{ font-size:13.5px; color:{C['body']}; margin-top:6px; font-weight:400; }}
.pills {{ display:flex; flex-wrap:wrap; gap:0; margin-top:15px; border-top:1px solid {C['line']}; border-bottom:1px solid {C['line']}; }}
.pill {{ font-size:7.8px; font-weight:600; letter-spacing:0.6px; color:{C['navy']}; padding:7px 14px 7px 0; margin-right:14px;
  text-transform:uppercase; position:relative; }}
.pill:before {{ content:""; display:inline-block; width:5px; height:5px; background:{C['gold']}; margin-right:7px; vertical-align:1px; }}
.cards {{ display:flex; gap:18px; margin-top:16px; }}
.cardb {{ flex:1; background:#fff; border:1px solid {C['line']}; border-top:3px solid {C['navy']}; border-radius:2px; padding:13px 18px 14px; }}
.cardb .lab {{ font-size:7.8px; font-weight:700; letter-spacing:0.6px; color:{C['muted']}; text-transform:uppercase; }}
.cardb .nm {{ font-size:12.5px; font-weight:700; color:{C['navy']}; margin-top:8px; line-height:1.35; }}
.cardb .ln {{ font-size:10.3px; color:{C['body']}; margin-top:3px; line-height:1.5; }}
.blurb {{ margin-top:17px; font-size:11px; line-height:1.72; color:{C['body']}; }}
.blurb b {{ color:{C['ink']}; font-weight:600; }}
.priceband {{ position:absolute; left:0; right:0; bottom:0.5in; height:1.36in; padding:0 0.7in;
  background:
    repeating-linear-gradient(135deg, rgba(255,255,255,.03) 0 1px, transparent 1px 22px),
    linear-gradient(100deg,#070d33 0%,{C['price1']} 45%,{C['price2']} 100%);
  display:flex; justify-content:space-between; align-items:center; }}
.priceband:before {{ content:""; position:absolute; left:0.7in; top:0; width:0.9in; height:3px; background:{C['gold']}; }}
.priceband .pl1 {{ color:#fff; font-size:10px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase; }}
.priceband .pl2 {{ color:#cfd6f5; font-size:10px; margin-top:8px; }}
.priceband .pl3 {{ color:#9fabe0; font-size:9px; margin-top:5px; }}
.priceband .amt {{ font-family:'Inter Display','Inter',sans-serif; color:#fff; font-size:44px; font-weight:600; letter-spacing:-1.2px;
  text-align:right; line-height:1; }}
.priceband .ai {{ color:{C['gold']}; font-size:8.5px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase; text-align:right; margin-top:7px; }}
.foot {{ position:absolute; left:0.7in; right:0.7in; bottom:0; border-top:1px solid {C['line']}; padding:11px 0;
  display:flex; justify-content:space-between; align-items:center; font-size:7.6px; letter-spacing:.3px; color:{C['muted']}; }}
/* ---- running pages ---- */
.phead {{ display:flex; justify-content:space-between; align-items:flex-end; padding:0.46in 0.7in 0; }}
.hlogo {{ height:0.56in; }}
.hr {{ text-align:right; }}
.hr1 {{ font-size:7.8px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase; color:{C['muted']}; }}
.hr2 {{ font-size:11.5px; font-weight:700; color:{C['navy']}; margin-top:3px; }}
.hrule {{ height:1px; background:{C['line']}; margin:11px 0.7in 0; position:relative; }}
.hrule:after {{ content:""; position:absolute; left:0; top:-1px; width:0.9in; height:3px; background:{C['gold']}; }}
.sec {{ padding:0 0.7in; margin-top:16px; }}
.h2 {{ display:flex; align-items:baseline; gap:10px; border-bottom:1px solid {C['line']}; padding-bottom:7px; }}
.h2 .sq {{ width:14px; height:2px; background:{C['sky']}; align-self:center; border-radius:0; }}
.h2 h2 {{ font-size:10.5px; font-weight:700; color:{C['navy']}; letter-spacing:0.6px; text-transform:uppercase; }}
ul.scope {{ list-style:none; margin-top:10px; }}
ul.scope li {{ position:relative; padding:4px 0 4px 16px; font-size:10.5px; line-height:1.58; color:{C['body']}; }}
ul.scope li:before {{ content:""; position:absolute; left:2px; top:11px; width:5px; height:5px; background:{C['sky']}; }}
ul.scope li b {{ color:{C['ink']}; font-weight:600; }}
.excl {{ margin-top:13px; background:#fbf7f6; border:1px solid #efe2df; border-left:3px solid {C['red_h']}; border-radius:2px; padding:13px 18px; }}
.excl h4 {{ color:{C['red_h']}; font-size:8.5px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase; margin-bottom:8px; }}
.excl .grid, .qual .grid {{ display:flex; flex-wrap:wrap; }}
.excl .x {{ width:50%; position:relative; padding:3px 8px 3px 16px; font-size:10px; color:#6b3a34; line-height:1.5; }}
.excl .x:before {{ content:"\\2013"; position:absolute; left:2px; top:3px; color:{C['red_h']}; font-weight:700; }}
.qual {{ margin-top:10px; background:{C['q_bg']}; border:1px solid {C['q_bd']}; border-left:3px solid {C['sky']}; border-radius:2px; padding:12px 18px; }}
.qual h4 {{ color:{C['navy']}; font-size:8.5px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase; margin-bottom:7px; }}
.qual .q {{ width:50%; position:relative; padding:3px 8px 3px 16px; font-size:9.8px; color:{C['body']}; line-height:1.45; }}
.qual .q:before {{ content:""; position:absolute; left:2px; top:9px; width:5px; height:1.5px; background:{C['sky']}; }}
table.mat {{ width:100%; border-collapse:collapse; margin-top:10px; }}
table.mat td {{ border-bottom:1px solid {C['line']}; padding:7px 14px; font-size:10.2px; vertical-align:top; }}
table.mat td.ml {{ width:28%; font-size:9.6px; font-weight:600; letter-spacing:.3px; color:{C['navy']}; }}
table.mat td.mv {{ color:{C['body']}; line-height:1.5; }}
.step {{ display:flex; gap:14px; align-items:flex-start; margin-top:10px; }}
.circ {{ min-width:26px; width:26px; height:26px; border-radius:50%; background:#fff; border:1.5px solid {C['navy']};
  color:{C['navy']}; font-weight:700; font-size:10.5px; display:flex; align-items:center; justify-content:center; }}
.sb .st {{ font-size:11.5px; font-weight:700; color:{C['navy']}; }}
.sb .sd {{ font-size:10.4px; color:{C['body']}; line-height:1.55; margin-top:2px; }}
.totbar {{ margin-top:12px; background:{C['navy']}; padding:12px 18px; position:relative;
  display:flex; justify-content:space-between; align-items:center; }}
.totbar:before {{ content:""; position:absolute; left:0; top:0; bottom:0; width:4px; background:{C['gold']}; }}
.totbar .t1 {{ color:#fff; font-size:9px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase; }}
.totbar .t2 {{ font-family:'Inter Display','Inter',sans-serif; color:#fff; font-size:19px; font-weight:600; }}
table.pay, table.sov {{ width:100%; border-collapse:collapse; margin-top:2px; }}
table.pay th, table.sov th {{ background:#fff; color:{C['muted']}; font-size:7.6px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase;
  text-align:left; padding:8px 14px; border-bottom:1.5px solid {C['navy']}; }}
table.pay td {{ font-size:10.2px; padding:8px 14px; border-bottom:1px solid {C['line']}; color:{C['body']}; }}
table.pay td.pl, table.pay td.pa {{ font-weight:600; color:{C['navy']}; }}
table.sov td {{ font-size:9.9px; padding:6px 14px; border-bottom:1px solid {C['line']}; color:{C['body']}; vertical-align:top; }}
table.sov td.si {{ font-weight:600; color:{C['navy']}; }}
table.sov td.sa {{ text-align:right; font-weight:600; color:{C['navy']}; white-space:nowrap; }}
table.sov tr.sub td {{ background:{C['card']}; font-weight:700; color:{C['navy']}; }}
table.sov tr.tot {{ background:{C['navy']}; }}
table.sov tr.tot td {{ background:transparent; color:#fff; font-weight:700; font-size:10.4px; border-bottom:none; }}
.glance {{ display:flex; margin-top:16px; border-top:1px solid {C['line']}; border-bottom:1px solid {C['line']}; }}
.glance .g {{ flex:1; padding:11px 14px 12px 0; }}
.glance .g + .g {{ padding-left:14px; border-left:1px solid {C['line']}; }}
.glance .gl {{ font-size:7.4px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase; color:{C['muted']}; }}
.glance .gv {{ font-family:'Inter Display','Inter',sans-serif; font-size:13px; font-weight:600; color:{C['navy']}; margin-top:5px; line-height:1.25; }}
.note {{ font-size:9px; font-style:italic; color:{C['muted']}; margin-top:8px; line-height:1.5; }}
ul.warr {{ list-style:none; margin-top:10px; }}
ul.warr li {{ position:relative; padding:4px 0 4px 16px; font-size:10.5px; line-height:1.52; color:{C['body']}; }}
ul.warr li:before {{ content:""; position:absolute; left:2px; top:10px; width:5px; height:5px; background:{C['gold']}; }}
ul.warr li b {{ color:{C['ink']}; font-weight:600; }}
table.opt {{ width:100%; border-collapse:collapse; margin-top:10px; }}
table.opt th {{ background:#fff; color:{C['muted']}; font-size:7.6px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase; text-align:left;
  padding:8px 14px; border-bottom:1.5px solid {C['navy']}; }}
table.opt td {{ font-size:10.2px; padding:8px 14px; border-bottom:1px solid {C['line']}; color:{C['body']}; vertical-align:top; }}
table.opt td.ol {{ font-weight:600; color:{C['navy']}; width:23%; }}
table.opt td.op {{ font-weight:700; color:{C['navy']}; text-align:right; width:14%; white-space:nowrap; }}
.optnote {{ font-size:9.2px; color:{C['muted']}; margin-top:8px; line-height:1.5; }}
.optnote b {{ color:{C['navy']}; }}
.accept {{ margin-top:15px; background:{C['acc_bg']}; border:1px solid {C['acc_bd']}; border-top:3px solid {C['navy']};
  border-radius:2px; padding:14px 18px; }}
.accept h4 {{ font-size:8.5px; font-weight:700; letter-spacing:0.6px; color:{C['navy']}; text-transform:uppercase; margin-bottom:7px; }}
.accept p {{ font-size:10.5px; line-height:1.62; color:{C['body']}; }}
.accept p b {{ color:{C['ink']}; font-weight:600; }}
.rov {{ display:flex; gap:16px; margin-top:8px; align-items:stretch; }}
.rk {{ flex:0 0 61%; border:1px solid {C['line']}; border-top:3px solid {C['navy']}; padding:6px; background:#fff; }}
.rk img {{ width:100%; display:block; }}
.rk .cap {{ font-size:7.8px; color:{C['muted']}; margin-top:5px; line-height:1.45; }}
.db {{ flex:1; border:1px solid {C['line']}; border-top:3px solid {C['gold']}; padding:10px 12px; background:#fff; }}
.db h4 {{ font-size:7.6px; font-weight:700; letter-spacing:0.6px; color:{C['navy']}; text-transform:uppercase; margin-bottom:6px; }}
.db table {{ width:100%; border-collapse:collapse; }}
.db td {{ font-size:9px; padding:5px 0; border-bottom:1px solid {C['line']}; vertical-align:top; }}
.db td.bl {{ color:{C['muted']}; width:38%; padding-right:6px; }}
.db td.bv {{ color:{C['ink']}; font-weight:600; }}
.db .br {{ display:block; font-weight:400; color:{C['muted']}; font-size:7.6px; margin-top:1px; }}
table.area {{ width:100%; border-collapse:collapse; margin-top:10px; }}
table.area th {{ color:{C['muted']}; font-size:7.6px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase; text-align:left;
  padding:6px 10px; border-bottom:1.5px solid {C['navy']}; }}
table.area td {{ font-size:9.6px; padding:4.5px 10px; border-bottom:1px solid {C['line']}; color:{C['body']}; }}
table.area .n {{ text-align:right; white-space:nowrap; }}
table.area td.an, table.area td.b {{ font-weight:600; color:{C['navy']}; }}
table.area tr.sub td {{ background:#f6f7fb; color:{C['ink']}; font-weight:600; }}
table.area tr.tot td {{ background:{C['navy']}; color:#fff; font-weight:700; border-bottom:0; }}
.srow {{ display:flex; gap:12px; margin-top:10px; }}
.srow .sc {{ flex:1; border-top:2px solid {C['line']}; padding-top:8px; }}
.srow .circ {{ margin-bottom:6px; }}
.srow .st {{ font-size:10px; font-weight:700; color:{C['navy']}; }}
.srow.tl .sc {{ border-top-color:{C['navy']}; padding-top:6px; }}
.srow.tl {{ margin-top:6px; }}
.srow .tn {{ color:{C['gold'] if 'gold' in C else C['navy']}; font-weight:700; margin-right:5px; }}
.srow .tw {{ font-size:8.4px; font-weight:700; color:{C['ink']}; margin-top:2px; }}
.srow .sd {{ font-size:8.4px; color:{C['body']}; line-height:1.5; margin-top:2px; }}
</style></head><body>

<div class="page">
  <div class="band">
    <div class="logocard"><img src="{d['_logo']}"><div class="grule"></div></div>
    <div class="cohead">
      <div class="c1">{BRAND['name_line1']}</div>
      <div class="c2">{BRAND['name_line2']}</div>
      <div class="c3">{BRAND['strip']}<br>{BRAND['web_phone']}</div>
      <div class="c4">{BRAND['licenses']}</div>
    </div>
  </div>
  <div class="pad">
    <div class="eyebrow">Proposal {d['proposal_no']} &nbsp;&middot;&nbsp; {d['issue_date']}</div>
    <h1 class="title">{d['title']}</h1>
    <div class="sub">Prepared exclusively for {d['client_name']}</div>
    <div class="pills">{pills}</div>
    <div class="cards">
      <div class="cardb"><div class="lab">Prepared For</div><div class="nm">{d['client_name']}</div>
        <div class="ln">{d['client_addr']}</div></div>
      <div class="cardb"><div class="lab">Project Details</div><div class="nm">{d['proj_type']}</div>
        <div class="ln">Project Site: {d.get('site','See Prepared For')}</div>
        <div class="ln">Scheduled Start: {d['start']}</div>
        <div class="ln">Estimated Duration: {d['duration']}</div>
        <div class="ln">Proposal No. {d['proposal_no']} &nbsp;&bull;&nbsp; {d['issue_date']}</div></div>
    </div>
    <div class="blurb">{d['blurb']}</div>
    {_glance(d.get('glance'))}
  </div>
  <div class="priceband">
    <div><div class="pl1">{d.get('total_label','TOTAL BASE BID')}</div>
      <div class="pl2">{d.get('price_sub', BRAND['price_sub_default'])}</div>
      <div class="pl3">{d['pay_summary']}</div></div>
    <div><div class="amt">{d['total']}</div><div class="ai">{d.get('price_tag', BRAND['price_tag_default'])}</div></div>
  </div>
  <div class="foot"><div>{FOOT}</div><div>{pg(1)}</div></div>
</div>

<div class="page">
  {_header(d)}
  <div class="sec">
    {_sec("Scope of Work &mdash; What's Included")}
    <ul class="scope">{_bullets(d['scope'])}</ul>
    <div class="excl"><h4>Not Included in This Scope</h4><div class="grid">{_excl(d['excluded'])}</div></div>
    {clar_html}
  </div>
  <div class="sec">
    {_sec(d.get('materials_title', 'Roof System &amp; Specifications'))}
    <table class="mat">{_matrows(d['materials'])}</table>
  </div>
  {p2_optionals}
  <div class="foot"><div>{FOOT}</div><div>{pg(2)}</div></div>
</div>

<div class="page">
  {_process_region}
</div>
</body></html>"""


def build_proposal(d, out_path, logo_path="assets/logo.png"):
    d = dict(d)
    d["_logo"] = _logo_uri(logo_path)
    out_path = str(out_path)
    tmp = Path(out_path).with_suffix(".html")
    tmp.write_text(build_html(d), encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(tmp.resolve().as_uri())
        pg.pdf(path=out_path, width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    return out_path


def qa_overflow(html_path, min_clear_px=40):
    """Return list of (page_no, clearance_px) where content sits closer than min_clear_px to the footer."""
    issues = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(Path(html_path).resolve().as_uri())
        res = pg.evaluate("""() => [...document.querySelectorAll('.page')].map((pg,i)=>{
            const foot = pg.querySelector('.foot').getBoundingClientRect().top;
            const band = pg.querySelector('.priceband');
            const limit = band ? band.getBoundingClientRect().top : foot;
            let bottom = 0;
            pg.querySelectorAll('.sec, .pad').forEach(e=>{ bottom = Math.max(bottom, e.getBoundingClientRect().bottom); });
            return [i+1, Math.round(limit - bottom)]; })""")
        b.close()
    for n, clear in res:
        if clear < min_clear_px:
            issues.append((n, clear))
    return res, issues
