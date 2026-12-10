"""Per-site diligence checklist (on-market + off-market top 20s) with the office/website for each open item.

Usage: python src/checklist.py inbox/MicroFlex_Site_Checklist.xlsx
Inputs: data/costar/b/final.csv (+testfit.json), data/offmarket/final.csv (+testfit.json).
Contains CoStar data (on-market rows): keep under the CoStar license.
"""
import json, sys
from pathlib import Path
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

L = {  # verified links (Dec 2026)
 "lex_zoning_letter": "https://www.lex-co.sc.gov/sites/lexco/files/Documents/Lexington%20County/Departments/Community%20Dev/Zoning/ZoningLetterRequestForm-%207.1.2025.pdf",
 "lex_zoning_faq": "https://lex-co.sc.gov/departments/community-development/zoning/zoning-faqs",
 "lex_cd_contact": "https://lex-co.sc.gov/departments/community-development/community-development-contact-us",
 "lex_rod": "https://www.lex-co.sc.gov/departments/register-deeds",
 "lex_ordinance": "https://lex-co.sc.gov/departments/community-development/zoning/zoning-ordinance-information",
 "gvl_zoning_letter": "https://greenvillecountysc.gov/apps/ZoningVerificationRequest/",
 "gvl_zoning_info": "https://greenvillecounty.org/Zoning/ZoningVerificationLetter.aspx",
 "gvl_rod": "https://greenvillecountysc.gov/ROD/SearchRecords.aspx",
 "gvl_gis": "https://www.gcgis.org/apps/greenvillejs/",
 "simp_planning": "https://www.simpsonville.com/planning/",
 "simp_commercial_guide": "https://www.simpsonville.com/wp-content/uploads/2024/11/development_guide_commercial.pdf",
 "metro_dev": "https://metroconnects.org/resources/policies-and-procedures/for-engineers-and-developers/",
 "columbia_utilities": "https://columbiascwater.net/wp-content/uploads/2025/06/11.21.2024-Developers-Guide-to-Utilities.pdf",
 "scdot_permits": "https://scdot.org/business/permits.aspx",
 "scdot_arms": "https://www.scdot.org/business/pdf/accessMgt/trafficEngineering/ARMS_2008.pdf",
 "fema": "https://msc.fema.gov/portal/home",
 "nwi": "https://www.fws.gov/program/national-wetlands-inventory/wetlands-mapper",
}
TOWN_LEX = "Town of Lexington Planning, 111 Maiden Ln, 803-356-5938 (code Ch. 155)"


def zoning_where(j):
    if j.startswith("Lexington County"): return "Lexington County zoning letter ($21): form", L["lex_zoning_letter"]
    if j == "Town of Lexington": return TOWN_LEX, None
    if j == "Greenville County": return "Greenville County online request ($10/parcel, up to 15 business days)", L["gvl_zoning_letter"]
    if j == "City of Simpsonville": return "Simpsonville Planning, 864-967-9526 (pre-application meeting)", L["simp_planning"]
    if j == "City of Greenville": return "City of Greenville Planning & Development (call; code not read)", None
    return f"{j} planning office", None


def sewer_where(r):
    s, d = str(r.get("sewer_250ft") or ""), str(r.get("sewer_district") or "")
    if "Town of Lexington" in s: return "Town of Lexington Engineering / Utilities, 803-356-5938", None
    if "JMWSC" in s: return "Joint Municipal Water & Sewer Commission (Lexington County): request availability", None
    if "METRO" in d: return "MetroConnects preliminary capacity request (then ReWa)", L["metro_dev"]
    if "SIMPSONVILLE" in d: return "City of Simpsonville (sewer district) and ReWa", L["simp_planning"]
    if "GREENVILLE" in d: return "City of Greenville sewer and ReWa", None
    return "No main found: ask Town of Lexington, JMWSC and City of Columbia Water", L["columbia_utilities"]


def rows(kind, f, tf):
    out = []
    for _, r in f.iterrows():
        pid = str(r.parcel_ids if kind == "On-market" else r.pid).split(";")[0].strip()
        t = tf.get(str(r.parcel_ids if kind == "On-market" else r.pid).replace(" ", ""), tf.get(pid, {}))
        j = str(r.jurisdiction); county = r.county
        zw, zl = zoning_where(j); sw, sl = sewer_where(r)
        by_right = r.use_verdict == "by_right"
        sewer_seen = bool(isinstance(r.sewer_250ft, str) and r.sewer_250ft)
        district = bool(isinstance(r.get("sewer_district"), str) and r.get("sewer_district"))
        fw = (r.sfha_share or 0) + (r.nwi_share or 0)
        relief = r.get("relief_ft")
        frontage = t.get("frontage_ft")
        lat, lon = r.lat, r.lon
        who = (f"Broker: {r.broker} · {r.contact} · {r.phone}" if kind == "On-market"
               else f"Owner: {r.owner} · {r.mail}")
        # readiness: what is still needed for "referral-ready"
        need = ["Confirm still available + price" if kind == "On-market" else "Reach owner: open to selling?",
                "Street View / drive-by check"]
        if not by_right: need.append("Town/city zoning answer")
        need.append("Zoning letter or staff email")
        if not sewer_seen: need.append("Sewer confirmation")
        if frontage is not None and frontage < 40: need.append("Legal access")
        out.append({
            "Book": kind, "Rank": int(r["rank"]),
            "Site": f"{r.address}, {r.city}", "County": county, "Parcel": pid,
            "Readiness": "1 · Screened lead",
            "Still needed for referral-ready": "; ".join(need),
            "Who to call (seller side)": who,
            "Price / availability": (f"Asking ${r.price:,.0f} ({r.days_on_market:,.0f} days on market): confirm active" if kind == "On-market"
                                     else "Unknown: not listed"),
            "Zoning district (county map)": f"✓ {r.zoning_map} · {j}",
            "Use allowed (code reading)": ("✓ " if by_right else "OPEN · ") + str(r.use_note),
            "Zoning letter: where": zw, "Zoning letter link": zl,
            "Sewer (GIS)": ("✓ main within 250 ft: " + str(r.sewer_250ft)) if sewer_seen else (("~ district: " + str(r.sewer_district)) if district else "✗ none found"),
            "Sewer letter: where": sw, "Sewer link": sl,
            "Flood + wetland (GIS)": f"✓ {fw:.0%} mapped" + (" (check delineation)" if fw > 0.02 else ""),
            "Relief": (f"{int(relief)} ft" + (" · get civil opinion" if relief >= 30 else "")) if pd.notna(relief) else "n/a",
            "Road frontage (parcel data)": ("✗ none/flag lot: check easement" if frontage is not None and frontage < 40 else f"✓ ~{int(frontage):,} ft" if frontage else "n/a"),
            "Driveway permit": "SCDOT (state road) or county (county road)", "SCDOT link": L["scdot_permits"],
            "Title / easements / covenants": "OPEN · title search", "Deeds link": L["lex_rod"] if county == "Lexington" else L["gvl_rod"],
            "Est. buildable SF (test-fit)": int(r.fit_est if kind == "On-market" else r.fit_sf),
            "Phase I environmental": "OPEN (before LOI)",
            "Street View": f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={lat:.6f},{lon:.6f}",
            "Map": r["map"],
        })
    return out


def main(out):
    on = pd.read_csv("data/costar/b/final.csv")
    on["phone"] = on["phone"].map(lambda v: (lambda d: f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 else d)(str(int(v))) if pd.notna(v) else "")
    on["address"] = on["address"].str.replace(r"\bUs-", "US-", regex=True).str.replace(r"\bhwy\b", "", regex=True).str.strip()
    off = pd.read_csv("data/offmarket/final.csv")
    tf_on = {str(r["parcel"]).replace(" ", ""): r for r in json.load(open("data/costar/b/testfit.json"))}
    tf_off = {str(r["parcel"]).replace(" ", ""): r for r in json.load(open("data/offmarket/testfit.json"))}
    df = pd.DataFrame(rows("On-market", on, tf_on) + rows("Off-market", off, tf_off))

    wb = Workbook(); hdr = PatternFill("solid", fgColor="14202B")

    def style(ws, widths):
        for c in ws[1]:
            c.fill = hdr; c.font = Font(color="FFFFFF", bold=True); c.alignment = Alignment(wrap_text=True, vertical="top")
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
                v = c.value
                if isinstance(v, str) and v.startswith("https://"):
                    c.hyperlink = v; c.value = "open"; c.font = Font(color="0B4F8A", underline="single")
                elif isinstance(v, str) and v.startswith("✓"): c.fill = PatternFill("solid", fgColor="E3F1E6")
                elif isinstance(v, str) and (v.startswith("OPEN") or v.startswith("✗")): c.fill = PatternFill("solid", fgColor="FFF6D6")
        for i, w in enumerate(widths, 1): ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = "D2"

    # 1. How to use / readiness levels
    ws = wb.active; ws.title = "Start here"
    lines = [
        ["MicroFlex site checklist: 20 on-market + 20 off-market sites"],
        [""],
        ["Readiness levels"],
        ["1 · Screened lead", "Passed the records screen: zoning map, code reading, flood, wetlands, sewer nearby, test-fit. Every site here is at this level."],
        ["2 · Referral-ready", "Seller side confirmed (listing active and price known, or owner open to offers) + Street View/drive-by shows nothing disqualifying + zoning confirmed by staff (letter or email) + sewer provider says service is available. This is the level to send Andy, unless he asks for less."],
        ["3 · LOI-ready", "Level 2 + title search (access, easements, covenants) + civil engineer's concept plan and grading opinion + Phase I scoped + a price range Andy has agreed to."],
        [""],
        ["Fastest path to level 2, per site", "1) Street View (link in each row). 2) Broker or owner call. 3) Zoning letter or email from the office in the row. 4) Sewer provider email. About a week of calls, mostly free; zoning letters cost $10 to $21."],
        [""],
        ["Colors", "Green = answered from public records. Yellow = open item. 'open' cells are links."],
        ["Note", "On-market rows contain CoStar listing data: keep this workbook within your CoStar license."],
    ]
    for l_ in lines: ws.append(l_)
    ws.column_dimensions["A"].width = 32; ws.column_dimensions["B"].width = 140
    for c in ("A1", "A3", "A8", "A10"): ws[c].font = Font(bold=True, size=12 if c == "A1" else 11)
    for row in ws.iter_rows():
        for c in row: c.alignment = Alignment(wrap_text=True, vertical="top")

    # 2. Checklist
    ws = wb.create_sheet("Site checklist")
    ws.append(list(df.columns))
    for r in df.itertuples(index=False): ws.append(list(r))
    style(ws, [11, 6, 30, 11, 16, 16, 40, 40, 30, 26, 34, 32, 8, 30, 34, 8, 20, 16, 22, 22, 8, 16, 8, 12, 16, 10, 8])

    # 3. Links
    ws = wb.create_sheet("Links")
    links = [
        ("Zoning", "Lexington County zoning verification letter form ($21)", L["lex_zoning_letter"]),
        ("Zoning", "Lexington County zoning FAQs (town limits; street-class access rules)", L["lex_zoning_faq"]),
        ("Zoning", "Lexington County zoning ordinance page (current Ord. 26-03)", L["lex_ordinance"]),
        ("Zoning", "Lexington County Community Development contacts (803-785-8121)", L["lex_cd_contact"]),
        ("Zoning", "Town of Lexington Planning: 111 Maiden Ln, 3rd floor, 803-356-5938 (code is Chapter 155)", None),
        ("Zoning", "Greenville County zoning verification: online request ($10 per parcel)", L["gvl_zoning_letter"]),
        ("Zoning", "Greenville County zoning verification: what the letter covers", L["gvl_zoning_info"]),
        ("Zoning", "City of Simpsonville Planning (864-967-9526)", L["simp_planning"]),
        ("Zoning", "City of Simpsonville commercial development guide", L["simp_commercial_guide"]),
        ("Sewer", "MetroConnects (Greenville County): engineers and developers, preliminary capacity", L["metro_dev"]),
        ("Sewer", "City of Columbia Water: developer's guide to utilities", L["columbia_utilities"]),
        ("Sewer", "Town of Lexington Engineering / Utilities: 803-356-5938; customer service 803-358-1581", None),
        ("Sewer", "Joint Municipal Water & Sewer Commission: contact through Lexington County (803-785-8121)", None),
        ("Title", "Lexington County Register of Deeds (online search: Online Services > ROD)", L["lex_rod"]),
        ("Title", "Greenville County Register of Deeds: public records search", L["gvl_rod"]),
        ("GIS", "Greenville County GIS map viewer", L["gvl_gis"]),
        ("Access", "SCDOT encroachment (driveway) permits", L["scdot_permits"]),
        ("Access", "SCDOT Access and Roadside Management Standards (driveway spacing)", L["scdot_arms"]),
        ("Flood", "FEMA Flood Map Service Center", L["fema"]),
        ("Wetlands", "USFWS Wetlands Mapper", L["nwi"]),
    ]
    ws.append(["Topic", "What it's for", "Link"])
    for t in links: ws.append(list(t))
    style(ws, [12, 90, 10])

    # 4. Andy call prep
    ws = wb.create_sheet("Andy call prep")
    qs = [
        ("Referral terms", "How do you pay or credit referrals, and when (signed LOI, closing)? Do you need the referral registered in writing before I share a site?"),
        ("Referral terms", "South Carolina generally requires a real estate license to be paid for brokerage activity. Should the fee run through a licensed broker or be structured another way? (Confirm with an SC real estate attorney or the SC Real Estate Commission.)"),
        ("What to send", "For a listed site, is the listing link, address and parcel ID enough, or do you want the one-page site sheet?"),
        ("What to send", "For an off-market site, do you want me to contact the owner first, or just send the parcel and owner record?"),
        ("Criteria", "Markets in order: Columbia, Greenville-Spartanburg, Charlotte, Raleigh-Durham? Any submarkets you want or want to avoid?"),
        ("Criteria", "Acreage range and building size you're targeting now; is a 2.5-ac site big enough? Do you phase larger sites?"),
        ("Criteria", "Ceiling on land price, per acre or total? Would you pay more on a retail corridor?"),
        ("Criteria", "By-right only, or would you go through a special exception or rezoning?"),
        ("Criteria", "Must-haves: public sewer, road frontage, visibility, proximity to rooftops or retail, truck access?"),
        ("Product", "Typical site plan: building depth, units per building, parking per unit, any outdoor storage? (So my test-fits match yours.)"),
        ("Product", "Tenant mix (trades, storage, gyms, studios): which matters for zoning classification and parking."),
        ("Process", "Your diligence order after a referral, and how quickly you decide. Who on your side do I send sites to?"),
        ("Process", "Do you already have brokers or sites in these markets, so I don't send duplicates?"),
        ("Process", "How many sites at a time, and how often?"),
    ]
    ws.append(["Topic", "Question for Andy"])
    for q in qs: ws.append(list(q))
    style(ws, [16, 120])
    ws.freeze_panes = "A2"

    wb.save(out); print("saved", out, len(df), "sites")


if __name__ == "__main__":
    main(sys.argv[1])
