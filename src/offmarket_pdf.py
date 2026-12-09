"""Off-market top-20 site book: same page format as the listing book, with the county owner record in place of the broker.

Usage: python src/offmarket_pdf.py  ->  docs/offmarket/MicroFlex_OffMarket_Top20.pdf
Inputs: data/offmarket/top30.csv, data/offmarket/enrich.json, images in docs/offmarket/img.
Owner names and mailing addresses are public county records. Availability, price and willingness to sell are unknown.
"""
import json, subprocess
from datetime import date
from pathlib import Path
import pandas as pd

from andy_pdf import CSS, BENCH, e, money

DROP = {"004496-01-014": "storage developer owner; 106 ft relief", "005596-02-036": "merged into the adjacent Dooley Rd parcel",
        "WG10010300109": "active trailer storage yard", "0292000101402": "active concrete plant",
        "WG10010200200": "active quarry or concrete yard", "0293000100600": "active truck lot",
        "0530050102908": "68 ft relief, irregular", "0338000100400": "irregular, pond, houses",
        "WG02030100109": "narrow strip, houses behind", "004499-01-042": "60 ft relief, 12% flood/wetland"}
ADJ = {"003516-01-003": 4, "WG10010200106": 2, "0335000100606": 2, "004498-03-067": -4, "005596-02-033": -3,
       "0323010100309": -3, "WG01050100300": -2}
PIEDMONT = "Piedmont"

READ = {
 "005596-02-037": ("Wooded 4.1 ac on the new Dooley Rd roundabout at the rebuilt US-1 / I-20 interchange (Exit 58); county ID allows the use by right; town sewer and water at the edge; flat (6 ft). The 2.45-ac parcel next door (005596-02-036, Busbee & Shull, held 33 years) could be assembled for about 6.5 ac.",
                   "Driveway spacing on the roundabout segment; family ownership (Harman et al.) may need several signatures.",
                   "Where SCDOT and the county would allow a driveway."),
 "003516-01-003": ("A cleared, flat 2.6-ac corner on Corley Mill Rd beside a large commercial building and its parking; county ID by right; town sewer and water at the edge. About 40K SF fits.",
                   "Smaller than ideal; a family real-estate company has held it 24 years and may be saving it for retail.",
                   "Whether the owner would sell, and at what price compared with retail pad values nearby."),
 "004498-03-067": ("3.2 ac of county ID near US-1 and I-20 (Exit 58); the aerial now shows the field graded; town sewer and water at the edge; flat (10 ft). Held 26 years.",
                   "No public road touches the parcel in county data, so it needs a recorded access easement to meet the county's street-access rule. The grading may mean something is planned.",
                   "The plat and deed for an access easement, and what the grading is for."),
 "006696-01-083": ("Cleared 2.6-ac corner on Old Barnwell Rd in Red Bank; county ID by right; JMWSC sewer within 250 ft; flat (14 ft). About 35.5K SF fits.",
                   "Houses on nearby lots; the current owner bought it about a year ago, so may have plans.",
                   "The owner's plans for it."),
 "005498-07-026": ("6.1 ac of county ID along I-20 near the SC-6 interchange (Exit 55), next to self-storage and commercial; JMWSC sewer; about 82K SF fits, so a partial purchase could work.",
                   "Long narrow strip with I-20 frontage but access only from the south side; storage next door competes for the same small users.",
                   "Access point and whether the owner would sell about 4 ac."),
 "004497-03-001": ("5.8 ac of county ID near I-20 with town sewer and water at the edge; about 77K SF fits.",
                   "Wooded triangle with houses on two sides (75 ft setbacks); 34 ft of relief.",
                   "Whether a 4-ac carve-out on the I-20 side works around the houses."),
 "005596-02-033": ("4.8 ac of county ID beside the I-20 ramp at Exit 58; town sewer and water; about 68K SF fits.",
                   "The owner is Lexington Health; it may be held for medical use. Irregular shape.",
                   "Whether Lexington Health considers it surplus."),
 "004498-02-012": ("4.5 ac of county ID wedged between the I-20 ramp and Cedar Rd at Exit 58; town sewer and water; about 65K SF fits.",
                   "Narrow wedge with interchange right-of-way on one side; family ownership (Caughman et al.).",
                   "Driveway location on Cedar Rd."),
 "005498-05-003": ("4.3 ac of county ID on Industrial Dr near I-20 Exit 55, next to new flex buildings; partly cleared; town sewer and water; about 60K SF fits. The neighboring parcel (-002) is listed at $980K, which sets a price reference.",
                   "L-shape; an out-of-town LLC paid $200K in 2018, so the seller's expectations may have climbed with the listing next door.",
                   "Whether the owner would sell, given the $980K ask next door."),
 "0529020102502": ("5.2 ac of county I-1 (flex space allowed by right) in the Greer industrial area under 1 mile from SC-14 / I-85; Metro sewer district; about 58K SF fits.",
                   "Irregular wooded strip between industrial buildings and an interstate ramp; access from Johns Rd only.",
                   "Driveway and sewer line location."),
 "0323010100306": ("3.85 ac of Simpsonville B-I (flex space named in the district purpose) behind small industrial buildings, with townhomes to the east: rooftops next door; city sewer district; about 48K SF fits.",
                   "Wooded; 10 ft buffer and fence along the townhomes; outdoor storage must be screened.",
                   "Owner interest (Pride Drive Holdings LLC, held 12 years)."),
 "0319000101100": ("3.0 ac of Simpsonville B-I between small industrial buildings and a contractor yard, townhomes to the south, near I-385; flat; city sewer district; about 41K SF fits.",
                   "Bought in June 2024 for $425K, so the owner may have its own plans.",
                   "Whether the 2024 buyer would sell."),
 "0323010100309": ("3.0 ac of Simpsonville B-I next to a truck terminal; city sewer district; about 41K SF fits.",
                   "Wedge shape beside heavy truck traffic: less appealing for small tenants; 44 ft of relief.",
                   "A fit check on the wide end."),
 "WG10010101300": ("3.4 ac of county I-1 near I-85 at Piedmont (SC-20); Metro sewer district; about 40K SF fits.",
                   "Wooded, by a rail line; the Piedmont area has fewer households nearby than Greer or Simpsonville.",
                   "Local demand: how far the nearest rooftops and retail are."),
 "WG10010200106": ("A cleared, flat 3.6-ac field with I-85 frontage at Piedmont; county I-1 by right; Metro sewer district; about 39K SF fits. High interstate visibility.",
                   "Piedmont's thinner household base; access is by a side road.",
                   "Local demand and the access road."),
 "WG01050100300": ("3.8 ac of county S-1 at a signalized corner on White Horse Rd, wrapping a convenience store; partly cleared; Metro sewer district; about 35K SF fits.",
                   "Irregular wrap-around shape; corridor traffic but older commercial surroundings.",
                   "Usable area after the store's lot is excluded."),
 "WG01050100201": ("5.8 ac of county S-1 behind a gas station at a signalized corner on White Horse Rd; Metro sewer district; about 77K SF fits, so a partial purchase could work.",
                   "Wooded; frontage mostly on the side road.",
                   "Whether the owner (Arcite Inc, held 14 years) would sell part."),
 "WG10010200114": ("6.7 ac of county I-1 with I-85 frontage at Piedmont; Metro sewer district; about 76K SF fits.",
                   "Wooded; Piedmont's thinner household base.",
                   "Local demand and a partial purchase."),
 "0335000100606": ("5.1 ac of cleared county I-1 between two large industrial buildings near Fountain Inn (I-385 Exit 23); Metro sewer district; about 60K SF fits.",
                   "Industrial park setting: good for trades, weaker for studios and gyms; far from rooftops.",
                   "Owner interest (270 Wilson Bridge LLC)."),
 "0574020101003": ("4.2 ac of county S-1 near Simpsonville with industrial buildings to the south and townhomes to the east; Metro sewer district; about 52K SF fits.",
                   "Wooded; buffer along the townhomes.",
                   "Owner interest (Star EV Real Estate LLC, held 4.5 years)."),
}


def chips(r):
    out = [("ok", "Use allowed by right") if r.use_verdict == "by_right" else ("warn", "Code not read")]
    if isinstance(r.sewer_250ft, str) and r.sewer_250ft: out.append(("ok", "Sewer main at edge"))
    elif isinstance(r.sewer_district, str) and r.sewer_district: out.append(("ok", "In sewer district"))
    else: out.append(("bad", "Sewer not found"))
    if pd.notna(r.relief_ft) and r.relief_ft >= 40: out.append(("warn", f"{int(r.relief_ft)} ft relief"))
    out.append(("warn", "Off-market: owner unknown to sell"))
    return "".join(f'<span class="chip {c}">{e(t)}</span>' for c, t in out)


def page(r, img):
    why, kill, first = READ[r.pid]
    screen_price = 500000 * r.gis_acres
    fw = (r.sfha_share or 0) + (r.nwi_share or 0)
    facts = [
        ("Acres", f"{r.gis_acres:.2f} (county GIS)"), ("Parcel", e(r.pid)),
        ("Owner", e(r.owner)), ("Mailing address", e(r.mail)),
        ("Last sale", (money(r.last_sale_price) if pd.notna(r.last_sale_price) and r.last_sale_price > 10 else "nominal / n/a") + (f" · {e(r.last_sale_date)}" if isinstance(r.last_sale_date, str) else "")),
        ("Years held", f"{r.years_held:.0f}" if pd.notna(r.years_held) else "n/a"),
        ("Assessed / fair market value", money(r.assessed)),
        ("Zoning (county map)", e(r.zoning_map)), ("Jurisdiction", e(r.jurisdiction)), ("Use permission", e(r.use_note)),
        ("Sewer", e(r.sewer_250ft) + " main within 250 ft" if isinstance(r.sewer_250ft, str) and r.sewer_250ft
         else (e(r.sewer_district) + " (district)" if isinstance(r.sewer_district, str) and r.sewer_district else "none found")),
        ("Water", e(r.water_250ft) + " main within 250 ft" if isinstance(r.water_250ft, str) and r.water_250ft else "not checked / none found"),
        ("Flood + wetland", f"{fw:.0%}"), ("Relief", f"{int(r.relief_ft)} ft" if pd.notna(r.relief_ft) else "n/a"),
        ("Existing buildings", f"{int(r.built_sf):,} SF" if r.built_sf else "none mapped"),
        ("Nearest growth node", f"{e(r.node)} · {r.node_mi:.1f} mi"),
    ]
    rows = "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in facts)
    return f"""
<section class="page">
  <div class="hdr"><div class="badge">{int(r['rank'])}</div>
    <div><div class="title">{e(r.address) or 'Unaddressed parcel'}, {e(r.city)}</div>
    <div class="sub">{e(r.county)} County · parcel {e(r.pid)} · <a href="{e(r['map'])}">Google Maps</a></div>
    <div style="margin-top:3pt">{chips(r)}</div></div></div>
  <div class="media">
    <img src="{img}/{int(r.costar_id)}_aerial.jpg" alt="Aerial">
    <div class="right">
      <img src="{img}/{int(r.costar_id)}_map.jpg" alt="Locator map">
      <div class="k2">
        <div><b>{r.gis_acres:.2f}</b><span>Acres</span></div>
        <div><b>{int(r.fit_sf):,}</b><span>Est. buildable SF</span></div>
        <div><b>{money(r.assessed)}</b><span>Assessed value</span></div>
        <div><b>{f'{r.years_held:.0f} yrs' if pd.notna(r.years_held) else 'n/a'}</b><span>Owner has held it</span></div>
      </div>
    </div>
  </div>
  <div class="cols">
    <table class="facts">{rows}</table>
    <div class="read">
      <h3>Why it's here</h3><p>{e(why)}</p>
      <h3>What could kill it</h3><p>{e(kill)}</p>
      <h3>Verify first</h3><p><b>{e(first)}</b></p>
      <div class="math">At the $500K/ac screen this parcel would cost about <b>{money(screen_price)}</b>, or <b>${screen_price / min(r.fit_sf, 60000):,.2f}</b> per buildable SF (benchmark ${BENCH:,.2f}). Asking price is unknown: the parcel is not listed.</div>
    </div>
  </div>
  <div class="foot">Off-market: not in the CoStar exports. Owner and sale data from the county record. Buildable SF is a code-based test-fit estimate, not a site plan.</div>
</section>"""


def main():
    t = pd.read_csv("data/offmarket/top30.csv")
    enr = json.load(open("data/offmarket/enrich.json"))
    t["relief_ft"] = t.pid.map(lambda p: enr.get(p, {}).get("RELIEF_FT"))
    t = t[~t.pid.isin(DROP)].copy()
    t["adj"] = t.pid.map(ADJ).fillna(0) - t.relief_ft.fillna(0).map(lambda v: 12 if v > 90 else 4 if v >= 40 else 0) \
        - t.node.fillna("").str.contains(PIEDMONT).astype(int) * 3
    t["final"] = t.score + t["adj"]
    t = t.sort_values(["final", "fit_sf"], ascending=False).head(20).reset_index(drop=True)
    t["rank"] = range(1, len(t) + 1)
    missing = set(t.pid) - set(READ)
    assert not missing, f"no read for {missing}"
    t.to_csv("data/offmarket/final.csv", index=False)
    out = Path("docs/offmarket"); img = "img"
    summary = "".join(
        f"<tr><td>{int(r['rank'])}</td><td>{e(r.address) or 'Unaddressed'}<br><span class='muted'>{e(r.city)} · {e(r.pid)}</span></td>"
        f"<td class='n'>{r.gis_acres:.1f}</td><td class='n'>{int(r.fit_sf):,}</td><td>{e(r.zoning_map)}</td>"
        f"<td>{e(str(r.owner)[:30])}</td><td class='n'>{f'{r.years_held:.0f}' if pd.notna(r.years_held) else 'n/a'}</td>"
        f"<td>{'main at edge' if isinstance(r.sewer_250ft, str) and r.sewer_250ft else 'district'}</td><td class='n'>{int(r.relief_ft) if pd.notna(r.relief_ft) else ''}</td></tr>"
        for _, r in t.iterrows())
    today = date.today().strftime("%B %-d, %Y")
    n_lex = (t.county == "Lexington").sum(); n_gvl = (t.county == "Greenville").sum()
    doc = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>MicroFlex Off-Market Top 20</title><style>{CSS}</style></head><body>
<section class="page band">
  <div class="muted small">MicroFlex land search · off-market parcels · Lexington and Greenville counties, SC · {today}</div>
  <h1>Twenty off-market parcels for owner outreach</h1>
  <p style="font-size:11pt;max-width:6.6in">These parcels are not listed in either CoStar export. They come from screening every 2.5 to 8 acre parcel in Lexington and Greenville counties against the zoning map, town limits, flood, wetland, building and sewer records and the adopted zoning codes, then test-fitting 1,000 SF units under each code's setbacks and reviewing every aerial.</p>
  <div class="kpis">
    <div class="kpi"><b>220</b><span>Strongest GIS candidates screened</span></div>
    <div class="kpi"><b>146</b><span>Passed every hard check</span></div>
    <div class="kpi"><b>20 of 20</b><span>Use allowed by right, code read</span></div>
    <div class="kpi"><b>{n_lex} / {n_gvl}</b><span>Lexington / Greenville County</span></div>
  </div>
  <h3>Bottom line</h3>
  <ul>
    <li><b>Start with:</b> #1 131 Corley Mill Rd (cleared, flat corner beside big commercial), #2 Dooley Rd at the new I-20 Exit 58 roundabout (with the parcel next door, about 6.5 ac) and #11 153 Industrial Dr (next to new flex; the neighbor's $980K listing sets a price reference). In the Upstate, #5 Pride Dr and #6 Richardson St in Simpsonville's B-I district.</li>
    <li><b>The Upstate does better off-market than on-market:</b> Simpsonville B-I and Greenville County I-1 and S-1 parcels allow flex by right, unlike most of the listed Greenville land.</li>
    <li><b>Every site here allows the use by right</b> under the code I read; none needs a town-code answer or a hearing.</li>
    <li><b>What's unknown on every page:</b> whether the owner will sell and at what price. Assessed values are shown for context, not as a price.</li>
    <li><b>Removed after aerial review:</b> four parcels that are working yards (trailer, truck, concrete, quarry), a storage-developer parcel on a steep slope, and three with poor shapes or steep ground.</li>
  </ul>
  <div class="foot">Research for owner and licensed-broker follow-up. Owner names and mailing addresses are public county records. Availability, price and willingness to sell are unknown.</div>
</section>
<section class="page">
  <h2>The 20 at a glance</h2>
  <table class="sum"><thead><tr><th>#</th><th>Site</th><th class="n">Acres</th><th class="n">Est. SF</th><th>Zoning</th><th>Owner</th><th class="n">Yrs held</th><th>Sewer</th><th class="n">Relief ft</th></tr></thead><tbody>{summary}</tbody></table>
  <div class="foot">Ranking weighs entitlement, sewer, test-fit, distance to growth nodes, slope, shape and what the aerial shows.</div>
</section>
<section class="page">
  <h2>Where they are</h2>
  <div class="maps" style="grid-template-columns:1fr 1fr"><div><div class="small muted">Columbia (Lexington County)</div><img src="{img}/overview_columbia.png"></div>
  <div><div class="small muted">Greenville County</div><img src="{img}/overview_upstate.png"></div></div>
  <h3>How to approach owners</h3>
  <ul>
    <li>Family-held parcels (#2 Dooley Rd, #10 Cedar Rd, #13 Augusta Rd) often need several heirs to agree; a broker who can reach all of them helps.</li>
    <li>Recent buyers (#6 Richardson St, bought 2024; #3 Old Barnwell Rd, bought 2025) may already have plans; ask before investing time.</li>
    <li>Institutional owners (#16, Lexington Health) sell surplus through a formal process; ask whether the parcel is surplus.</li>
    <li>Out-of-state LLC owners (mailing addresses shown) are often investors open to an unsolicited offer.</li>
  </ul>
  <div class="foot">Overview maps: Esri light gray canvas.</div>
</section>
{''.join(page(r, img) for _, r in t.iterrows())}
<section class="page">
  <h2>How the numbers were made, and what is still open</h2>
  <ul>
    <li>Candidates: every 2.5 to 8 acre parcel in target zoning in Lexington County (vacant-coded, 368) and Greenville County (no building over 1,500 SF, 312); the 220 strongest by GIS score were screened in full, minus anything in the CoStar exports or found listed in the pilot.</li>
    <li>Zoning district from the official zoning map layer; town limits from county GIS; use permission from Lexington County Ord. 26-03 (Sec. 21.31, 22.02, 23.60), Greenville County Zoning Ordinance (amended through Oct. 6, 2026), and the Simpsonville code.</li>
    <li>Buildable SF: 50 ft deep buildings of about 1,000 SF units facing an 18 + 24 + 18 ft parking court; each code's setbacks; 75 ft next to houses and Restrictive districts in Lexington County; 12% of the site for detention; buildings up to 12,000 SF.</li>
    <li>Sewer: Lexington County line layer (mains within 250 ft); Greenville County sewer-district polygons only, so line location and capacity still need the provider.</li>
    <li>Owner, mailing address, last sale and assessed value: county parcel records read on {today}.</li>
  </ul>
  <h3>Still open on every site</h3>
  <ul><li>Owner willingness and price (your outreach).</li><li>Sewer line location and capacity in Greenville County.</li><li>A zoning verification letter before an LOI.</li><li>Grading cost where relief is over 30 ft.</li></ul>
  <div class="foot">Prepared with Claude from public county records.</div>
</section></body></html>"""
    (out / "offmarket.html").write_text(doc)
    subprocess.run(["node", str(Path(__file__).with_name("print_pdf.js")), str((out / "offmarket.html").resolve()),
                    str((out / "MicroFlex_OffMarket_Top20.pdf").resolve())], check=True)
    print(t[["rank", "pid", "address", "city", "final", "fit_sf", "relief_ft"]].to_string())


if __name__ == "__main__":
    main()
