"""Top-20 site book for Andy: HTML rendered to PDF with Chromium.

Usage: python src/andy_pdf.py data/costar/b docs/andy  ->  docs/andy/MicroFlex_Top20_Sites.pdf
Inputs: final.csv (ranked), analysis.csv, enrich.json in the folder; images in docs/andy/img.
Contains CoStar data: the PDF is for internal use under the CoStar license.
"""
import html, json, sys
from datetime import date
from pathlib import Path
import pandas as pd

BENCH = 500000 / (0.30 * 43560)  # land $ per buildable SF at the $500K/ac screen and 0.30 FAR = $38.26
YIELD = 0.07

# Curated read (aerials, county records, codes, test-fits), 9 Dec 2026.
READ = {
 8904802: ("Wooded 4.3-ac rectangle with about 1,200 ft of US-378 frontage west of Lexington. Unincorporated county ID allows contractor, trade and warehouse uses by right; town sewer and water mains run along the edge; flat enough (18 ft of relief); no flood or wetland.",
           "Tree clearing; one house nearby triggers a 75 ft setback on that side; the corridor turns rural west of here; at $280K/ac land is about $25 per buildable SF.",
           "The seller's floor price, and an SCDOT driveway permit on US-378."),
 11332107: ("$275K for 3.5 ac, the cheapest land per buildable foot in the book (about $7.60). County zoning map shows C2, which allows the use; on the market 2,473 days, so the seller should be motivated.",
            "Wooded lot inside a residential neighborhood: houses on most sides cut the fit to about 36K SF and invite neighbor pushback. CoStar lists C1, which would not allow the use. No sewer main in the county layer (the area is likely City of Columbia sewer, which that layer does not show).",
            "A county zoning letter (C1 or C2) and the sewer provider."),
 22810864: ("$350K for 3.1 ac near I-26 in West Columbia; county ID; a Joint Municipal Water & Sewer Commission main within 250 ft; a new listing (35 days).",
            "Only about 33K SF fits because houses next door trigger 75 ft setbacks. The owner paid $75K in 2016, so the ask is well above basis.",
            "Whether the existing woods qualify for the county's 50% buffer reduction (total screening), which would lift the fit to about 40K SF."),
 12664524: ("6.6 ac of county ID (two parcels) at $800K, $124K/ac; flat (12 ft of relief); room for a 60K SF first phase and more; town water at the edge.",
            "No sewer main within 250 ft in the county layer; houses to the north.",
            "Distance and cost to the nearest sewer main."),
 9256013: ("3.85 ac of county ID beside new commercial construction on a divided highway; town sewer and water at the edge; about 58K SF fits.",
           "$1.5M ($355K/ac) against a $325K purchase in February 2021; a 2,132 SF building to remove.",
           "Access from Beekeeper Ct, and how far the seller will move off a 4.6x markup."),
 7370523: ("Signalized corner on US-378 next to a contractor yard; partly cleared; town sewer and water; county ID.",
           "$459K/ac and only about 36K SF fits, so land runs about $42 per buildable SF. Bought for $595K in 2022.",
           "Price. At $1.0M the land cost drops to about $28 per buildable SF."),
 17496139: ("A 2.5-ac corner carve-out of an 11-ac tract at US-378 and Wise Ferry Rd, near a medical and school campus; flat (8 ft); town sewer and water.",
            "$1.5M for 2.5 ac ($600K/ac) and a 36K SF ceiling: an exception case.",
            "Exactly which 2.5 ac is offered, and whether 3.5 to 4 ac is available at a lower price per acre."),
 10324587: ("4 ac wooded next to a subdivision and a church, $625K ($155K/ac); town sewer and water at the edge.",
            "Inside the Town of Lexington, whose code I have not read; the listing says Limited Commercial, which may not allow the use. Houses adjoin. Listed 2,477 days.",
            "Town of Lexington planning: is small-bay flex allowed in this district?"),
 12308974: ("4.2 ac between S Lake Dr (arterial) and New Orangeburg Rd; county ID; JMWSC water.",
            "Wedge shape; no sewer main within 250 ft in county data; houses nearby hold the fit to about 44K SF; $1.3M ($312K/ac); listed 1,967 days.",
            "Where the nearest sewer main is and who serves it."),
 10108031: ("6.5 ac at $1.1M ($168K/ac) with town sewer and water and county ID; about 81K SF fits, so you could buy about 4 ac or phase it; listed 1,154 days.",
            "About 120 ft of elevation change across the parcel: a steep wooded hillside that could need heavy grading and retaining walls. Irregular shape and narrow frontage on Sunset; Public Storage across the street and a storage ground-lease site at 5150 Sunset.",
            "A civil engineer's look at the topography before anything else."),
 1348686: ("4.2 ac at I-20 Exit 55 next to new flex buildings and a gas station; $980K ($233K/ac); compact and fairly flat (16 ft); town sewer and water.",
           "Inside the Town of Lexington: town code governs and has not been read (listing says Industrial).",
           "Town of Lexington planning: is small-bay flex allowed?"),
 10143568: ("$225K for 3.9 ac ($53K/ac) with town sewer and water at the edge.",
            "58 ft of relief, partly graded, odd shape; inside the Town of Lexington (code not read); on the market 3,691 days (about 10 years), so ask why it has not sold.",
            "Town use permission, and the history of the site."),
 22164170: ("A graded 2.6-ac corner at a signal on Augusta Hwy and Calks Ferry Rd, beside self-storage and a warehouse; county ID; JMWSC water.",
            "Small (about 38K SF fits); no sewer main within 250 ft in county data; storage next door competes for the same small users; $405K/ac.",
            "Sewer availability."),
 16884238: ("Greenville County I-1 (Flex Space allowed by right) in the Greer/Taylors industrial area: 6.7 ac at $900K ($134K/ac); about 83K SF fits.",
            "The aerial shows a circular ground pattern around a central structure, typical of an AM radio tower, and the owner is a radio company. Flag lot with about 36 ft of street frontage; 44 ft of relief; houses to the west.",
            "Is there an active tower or tower lease? If so, pass."),
 13968182: ("Cleared and flat (10 ft) directly behind gas, fast food and retail on the corridor, with townhomes to the south: the behind-retail pattern. Town sewer, JMWSC water, county ID.",
            "$2.75M ($462K/ac) is about $46 per buildable SF; no public-street frontage in the parcel data (access by Bo Tire Way); 75 ft setbacks to the townhomes.",
            "Legal access, and whether the seller will sell about 4 ac."),
 10551679: ("Red Bank: 4.4 ac in a busy retail cluster on Platt Springs Rd; county ID; JMWSC sewer and water.",
            "Priced as retail pads: $3.5M ($776K/ac), against a $1.755M purchase in 2018; irregular shape; a 1,331 SF building. Better suited to retail.",
            "Only worth a call if a back portion could be bought at a fraction of the per-acre ask."),
 21014096: ("Lot 5 of a business park near I-385 in Simpsonville; 5 ac at $1.33M ($269K/ac); in the city sewer district.",
            "City B-G zoning: construction service only by special exception, warehousing not allowed. Irregular, with a pond.",
            "Simpsonville planning: how they would classify MicroFlex in B-G, and the special-exception timeline."),
 9988422: ("$415K for 5.1 ac ($82K/ac) near I-20 Exit 55 with town sewer and water.",
           "Triangular wedge; 48 ft of relief; a mobile-home park adjoins; inside the Town of Lexington (code not read).",
           "Town use permission and a quick fit check on the wide end."),
 22386396: ("$425K for 4.3 ac ($89K/ac) on Augusta Rd with town sewer and water.",
            "46 ft of relief; a pond and stream edge; subdivision adjoins; inside the Town of Lexington (code not read).",
            "Town use permission and where the stream buffer falls."),
 21284707: ("$600K for 6.2 ac ($94K/ac) in Greenville, wrapping an apartment complex and behind a large distribution building: rooftops next door; city sewer district.",
            "City of Greenville RC-2 code not read; L-shaped; 56 ft of relief; stream edge.",
            "City of Greenville planning: is small-bay flex allowed in RC-2?"),
}

CSS = """
@page { size: Letter; margin: 0.45in 0.5in 0.5in 0.5in; }
* { box-sizing: border-box; }
body { font-family: Inter, 'DejaVu Sans', sans-serif; color: #14202b; font-size: 9.4pt; line-height: 1.38; margin: 0; }
h1 { font-size: 30pt; line-height: 1.05; margin: 0 0 10pt; letter-spacing: -0.01em; }
h2 { font-size: 16pt; margin: 0 0 8pt; }
h3 { font-size: 10.5pt; margin: 10pt 0 4pt; }
p { margin: 0 0 6pt; }
.page { page-break-after: always; position: relative; height: 10.0in; overflow: hidden; }
.page:last-child { page-break-after: auto; }
.muted { color: #5b6772; }
.small { font-size: 8pt; }
.band { border-top: 7pt solid #f2c230; padding-top: 14pt; }
.kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6pt; margin: 10pt 0; }
.kpi { background: #f1f4f7; border-radius: 4pt; padding: 7pt 8pt; }
.kpi b { display: block; font-size: 15pt; line-height: 1.1; }
.kpi span { font-size: 7.6pt; color: #5b6772; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; vertical-align: top; padding: 3pt 5pt; border-bottom: 0.6pt solid #d9dee3; }
th { font-weight: 600; color: #5b6772; font-size: 7.6pt; }
td.n, th.n { text-align: right; white-space: nowrap; }
.sum td, .sum th { font-size: 7.7pt; padding: 2.6pt 4pt; }
.hdr { display: flex; align-items: center; gap: 10pt; margin-bottom: 6pt; }
.badge { flex: none; width: 34pt; height: 34pt; border-radius: 50%; background: #c1121f; color: #fff; font-weight: 700;
         font-size: 15pt; display: flex; align-items: center; justify-content: center; }
.title { font-size: 15pt; font-weight: 700; line-height: 1.1; }
.sub { color: #5b6772; font-size: 8.4pt; }
.chip { display: inline-block; font-size: 7.6pt; font-weight: 600; padding: 1pt 6pt; border-radius: 9pt; margin-right: 4pt; }
.ok { background: #dbe9f6; color: #0b4f8a; } .warn { background: #fdf0c4; color: #6b5200; } .bad { background: #f8d7da; color: #8a1520; }
.media { display: grid; grid-template-columns: 1.5fr 1fr; gap: 8pt; }
.media img { width: 100%; display: block; border-radius: 3pt; }
.right { display: flex; flex-direction: column; gap: 6pt; }
.k2 { display: grid; grid-template-columns: 1fr 1fr; gap: 5pt; }
.k2 div { background: #f1f4f7; border-radius: 3pt; padding: 5pt 6pt; }
.k2 b { display: block; font-size: 12.5pt; line-height: 1.1; }
.k2 span { font-size: 7.2pt; color: #5b6772; }
.cols { display: grid; grid-template-columns: 1fr 1.1fr; gap: 12pt; margin-top: 8pt; }
.facts td:first-child { color: #5b6772; width: 34%; }
.facts td { font-size: 8.2pt; padding: 2.2pt 4pt; }
.read h3:first-child { margin-top: 0; }
.math { background: #f1f4f7; border-left: 3pt solid #0b4f8a; padding: 5pt 7pt; margin-top: 7pt; font-size: 8.2pt; }
.foot { position: absolute; bottom: 0; left: 0; right: 0; font-size: 7pt; color: #8793a0; border-top: 0.5pt solid #d9dee3; padding-top: 3pt; }
.maps { display: grid; grid-template-columns: 1.55fr 1fr; gap: 10pt; }
.maps img { width: 100%; border: 0.6pt solid #d9dee3; }
ul { margin: 0 0 6pt 14pt; padding: 0; } li { margin-bottom: 3pt; }
"""


def money(v, k=False):
    if v is None or pd.isna(v): return "n/a"
    return f"${v/1000:,.0f}K" if k else f"${v:,.0f}"


def e(s):
    return html.escape("" if s is None or (isinstance(s, float) and pd.isna(s)) else str(s))


def chips(r):
    out = []
    use = str(r.use_verdict)
    out.append(("ok", "Use allowed by right") if use == "by_right" else ("warn", "Special exception") if use == "special_exception"
               else ("warn", "Town/city code not read"))
    sew = str(r.sewer_250ft) if isinstance(r.sewer_250ft, str) and r.sewer_250ft else ""
    out.append(("ok", "Sewer main at edge") if sew else ("ok", "In sewer district") if isinstance(r.sewer_district, str) and r.sewer_district
               else ("bad", "Sewer not found"))
    if r.price_per_acre and r.price_per_acre > 500000: out.append(("warn", "Over $500K/ac"))
    if r.relief_ft and r.relief_ft >= 40: out.append(("warn", f"{int(r.relief_ft)} ft relief"))
    return "".join(f'<span class="chip {c}">{e(t)}</span>' for c, t in out)


def land_math(r):
    lp = r.land_per_sf
    if lp is None or pd.isna(lp): return "Unpriced: land cost per buildable SF not computed."
    d = lp - BENCH
    per_unit = abs(d) * YIELD * 1000 / 12
    if d > 0:
        return (f"Land is <b>${lp:,.2f}</b> per buildable SF, ${d:,.2f} above the ${BENCH:,.2f} implied by the $500K/ac screen. "
                f"At a 7% yield on cost that needs about <b>${per_unit:,.0f}/month more rent per 1,000 SF unit</b> to break even with a screen-price site.")
    return (f"Land is <b>${lp:,.2f}</b> per buildable SF, ${-d:,.2f} below the ${BENCH:,.2f} implied by the $500K/ac screen: "
            f"worth about <b>${per_unit:,.0f}/month per 1,000 SF unit</b> of rent cushion at a 7% yield.")


def site_page(r, img):
    why, kill, first = READ.get(int(r.costar_id), ("", "", ""))
    fw = (r.sfha_share or 0) + (r.nwi_share or 0)
    carve = isinstance(r.acreage_note, str) and "carve-out" in r.acreage_note
    facts = [
        ("Acres", f"{r.costar_acres:.2f} listed (CoStar) · {r.gis_acres:.2f} county GIS" + (" · carve-out" if carve else "")),
        ("Parcel(s)", e(r.parcel_ids)),
        ("Owner (county)", e(r.owners)),
        ("Last sale (CoStar)", (money(r.last_sale_price) + " · " + e(r.last_sale_date)) if pd.notna(r.last_sale_price) else "n/a"),
        ("Zoning", f"listing: {e(r.listed_zoning) or 'n/a'} · county map: {e(r.zoning_map) or 'n/a'}"),
        ("Jurisdiction", e(r.jurisdiction)),
        ("Use permission", e(r.use_note)),
        ("Sewer", e(r.sewer_250ft) + " main within 250 ft" if isinstance(r.sewer_250ft, str) and r.sewer_250ft
         else (e(r.sewer_district) + " (district)" if isinstance(r.sewer_district, str) and r.sewer_district else "none found in county data")),
        ("Water", e(r.water_250ft) + " main within 250 ft" if isinstance(r.water_250ft, str) and r.water_250ft else "not checked / none found"),
        ("Flood + wetland", f"{fw:.0%}" + (f" ({e(r.nwi_types)})" if isinstance(r.nwi_types, str) and r.nwi_types else "")),
        ("Relief", f"{int(r.relief_ft)} ft" if pd.notna(r.relief_ft) else "n/a"),
        ("Existing buildings", f"{int(r.built_sf):,} SF" if r.built_sf else "none mapped"),
        ("Days on market", f"{int(r.days_on_market):,}"),
        ("Listing", f"CoStar #{int(r.costar_id)}" + (f" · {e(r.name)}" if isinstance(r.name, str) else "")),
        ("Broker", f"{e(r.broker)} · {e(r.contact)} · {e(r.phone)}"),
    ]
    frows = "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in facts)
    return f"""
<section class="page">
  <div class="hdr"><div class="badge">{int(r['rank'])}</div>
    <div><div class="title">{e(r.address)}, {e(r.city)}</div>
    <div class="sub">{e(r.submarket)} submarket · {e(r.county)} County · <a href="{e(r["map"])}">Google Maps</a></div>
    <div style="margin-top:3pt">{chips(r)}</div></div></div>
  <div class="media">
    <img src="{img}/{int(r.costar_id)}_aerial.jpg" alt="Aerial">
    <div class="right">
      <img src="{img}/{int(r.costar_id)}_map.jpg" alt="Locator map">
      <div class="k2">
        <div><b>{money(r.price)}</b><span>Asking price</span></div>
        <div><b>{money(r.price_per_acre, True)}</b><span>Per acre</span></div>
        <div><b>{int(r.fit_est):,}</b><span>Est. buildable SF</span></div>
        <div><b>{'$' + format(r.land_per_sf, ',.2f') if pd.notna(r.land_per_sf) else 'n/a'}</b><span>Land $ / buildable SF</span></div>
      </div>
    </div>
  </div>
  <div class="cols">
    <table class="facts">{frows}</table>
    <div class="read">
      <h3>Why it's here</h3><p>{e(why)}</p>
      <h3>What could kill it</h3><p>{e(kill)}</p>
      <h3>Verify first</h3><p><b>{e(first)}</b></p>
      <div class="math">{land_math(r)}</div>
    </div>
  </div>
  <div class="foot">Aerial: Esri World Imagery, parcel outline from county GIS. Buildable SF is a code-based test-fit estimate, not a site plan. Listing data: CoStar, internal use. Availability and price per the listing broker.</div>
</section>"""


def main(folder, outdir):
    folder, outdir = Path(folder), Path(outdir)
    f = pd.read_csv(folder / "final.csv")
    f["phone"] = f["phone"].map(lambda v: (lambda d: f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 else d)(str(int(v))) if pd.notna(v) else "")
    f["address"] = f["address"].str.replace(r"\bUs-", "US-", regex=True).str.replace(r"\bhwy\b", "", regex=True).str.strip()
    A = pd.read_csv(folder / "analysis.csv")
    img = "img"
    # market stats from the screened export
    s = A[(A.status == "Y") & A.price.notna() & A.listing_acres.between(2, 15)]
    st = (s.groupby(["market", "submarket"]).agg(n=("price", "size"), med=("price_per_acre", "median")).reset_index())
    st = st[st.n >= 8].sort_values(["market", "med"])
    dom = A[A.status == "Y"].groupby("market").days_on_market.agg(["size", "median", lambda x: int((x > 730).sum())]).reset_index()
    dom.columns = ["market", "n", "median", "over2"]

    rows = "".join(
        f"<tr><td>{int(r['rank'])}</td><td>{e(r.address)}<br><span class='muted'>{e(r.city)} · {e(r.submarket)}</span></td>"
        f"<td class='n'>{r.costar_acres:.1f}</td><td class='n'>{money(r.price)}</td><td class='n'>{money(r.price_per_acre, True)}</td>"
        f"<td class='n'>{int(r.fit_est):,}</td><td class='n'>{'$' + format(r.land_per_sf, ',.0f') if pd.notna(r.land_per_sf) else 'n/a'}</td>"
        f"<td>{chips(r)}</td></tr>" for _, r in f.iterrows())
    mkt = "".join(f"<tr><td>{e(r.market)}</td><td>{e(r.submarket)}</td><td class='n'>{r.n}</td><td class='n'>{money(r.med, True)}</td></tr>"
                  for r in st.itertuples())
    domr = "".join(f"<tr><td>{e(r.market)}</td><td class='n'>{r.n}</td><td class='n'>{int(r.median):,}</td><td class='n'>{r.over2}</td></tr>"
                   for r in dom.itertuples())
    today = date.today().strftime("%B %-d, %Y")
    doc = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>MicroFlex Top 20 Sites</title><style>{CSS}</style></head><body>
<section class="page band">
  <div class="muted small">MicroFlex land search · Columbia and Greenville-Spartanburg, SC · {today}</div>
  <h1>Twenty sites worth a call, with what to check first on each</h1>
  <p style="font-size:11pt;max-width:6.6in">From 431 CoStar land listings, screened against county parcel, zoning-map, flood, wetland, utility and building records and the adopted zoning codes, 204 remain viable. These are the best 20 overall. Each was test-fitted for 1,000 SF units facing a parking court under its own code's setbacks.</p>
  <div class="kpis">
    <div class="kpi"><b>431</b><span>CoStar listings screened</span></div>
    <div class="kpi"><b>204</b><span>Still viable after county checks</span></div>
    <div class="kpi"><b>13 of 20</b><span>Use allowed by right, code read</span></div>
    <div class="kpi"><b>{int(dom[dom.market=='Columbia, SC']['median'].iloc[0]):,} days</b><span>Median time on market, Columbia land</span></div>
  </div>
  <h3>Bottom line</h3>
  <ul>
    <li><b>Strongest documented sites:</b> #1 668 W US-378 (by right, sewer at edge, 48K SF, $25/SF land), #3 Old Dunbar Rd ($350K, sewer, by right) and #5 Beekeeper Ct (by right, sewer, 58K SF, but priced 4.6x its 2021 sale).</li>
    <li><b>Best value if the open item clears:</b> #2 Bush River Rd ($275K; confirm zoning and sewer), #4 455 Burton ($800K for 6.6 ac; confirm sewer), #12, #18 and #19 in the Town of Lexington ($225K to $425K; confirm the town allows the use).</li>
    <li><b>Best location, highest price:</b> #15 Bo Tire Way sits directly behind retail but costs about $46 per buildable SF.</li>
    <li><b>One phone call unlocks five sites:</b> the Town of Lexington's use table decides #8, #11, #12, #18 and #19.</li>
    <li><b>Columbia land sits:</b> half the active listings have been up more than {int(dom[dom.market=='Columbia, SC']['median'].iloc[0]):,} days and {int(dom[dom.market=='Columbia, SC']['over2'].iloc[0])} more than two years. Asking prices look negotiable.</li>
    <li><b>The Upstate is thin by right:</b> Greenville County's C-2 and C-3 districts do not allow flex space, and Richland and Spartanburg have no public parcel data to verify against, so 17 of the 20 are in Lexington County.</li>
  </ul>
  <div class="foot">Prepared for internal MicroFlex review. Contains CoStar data under the firm's license. Research for licensed-broker follow-up; availability and price are as the listing broker reports them.</div>
</section>

<section class="page">
  <h2>The 20 at a glance</h2>
  <table class="sum"><thead><tr><th>#</th><th>Site</th><th class="n">Acres</th><th class="n">Ask</th><th class="n">$/ac</th><th class="n">Est. SF</th><th class="n">Land $/SF</th><th>Status</th></tr></thead><tbody>{rows}</tbody></table>
  <p class="small muted" style="margin-top:6pt">Est. SF: code-based test-fit (carve-outs scaled to the listed acres), capped at 60K for land $/SF. Land $/SF benchmark at the $500K/ac screen: ${BENCH:,.2f}.</p>
  <div class="foot">Ranking weighs verified entitlement and sewer, fit, land cost per buildable SF, growth submarket, slope and site issues.</div>
</section>

<section class="page">
  <h2>Where they are</h2>
  <div class="maps"><div><div class="small muted">Columbia (Lexington County)</div><img src="{img}/overview_columbia.png"></div>
  <div><div class="small muted">Greenville-Spartanburg</div><img src="{img}/overview_upstate.png"></div></div>
  <h3>Market context from the same CoStar export</h3>
  <div class="cols" style="grid-template-columns:1.3fr 1fr">
    <table><thead><tr><th>Market</th><th>Submarket</th><th class="n">Listings</th><th class="n">Median $/ac</th></tr></thead><tbody>{mkt}</tbody></table>
    <div><table><thead><tr><th>Market</th><th class="n">Active</th><th class="n">Median days</th><th class="n">Over 2 yrs</th></tr></thead><tbody>{domr}</tbody></table>
    <h3>Rent benchmark</h3><p>MicroFlex Alabama units start at $1,535 to $1,995 a month for 1,000 to 1,550 SF (company website), about $17 to $19 per SF per year. Local listings for 1,700 to 2,700 SF flex in Columbia and Greenville run about $11 to $16.50. Whether a 1,000 SF finished bay earns a premium over those is the biggest economic unknown.</p></div>
  </div>
  <div class="foot">Submarkets with at least 8 priced listings of 2 to 15 acres.</div>
</section>

{''.join(site_page(r, img) for _, r in f.iterrows())}

<section class="page">
  <h2>What we still need, and how each item gets answered</h2>
  <table><thead><tr><th>Gap</th><th>Why it matters</th><th>How to close it</th></tr></thead><tbody>
  <tr><td>Town of Lexington use table</td><td>Decides five sites (#8, #11, #12, #18, #19)</td><td>One call to Town of Lexington planning; ask for the district and whether small-bay flex (contractor, storage, light assembly, studio, gym) is permitted.</td></tr>
  <tr><td>Sewer on four sites</td><td>#2, #4, #9, #13 show no main within 250 ft in the county layer, which omits some providers (City of Columbia, Cayce).</td><td>Ask the Town of Lexington, the Joint Municipal Water &amp; Sewer Commission and the City of Columbia for line maps or a willingness-to-serve letter.</td></tr>
  <tr><td>Rent premium for 1,000 SF bays</td><td>Sets how much land cost the product can carry.</td><td>MicroFlex's own Alabama rent roll and lease-up; CoStar lease comps under 2,500 SF for Columbia and Greenville-Spartanburg.</td></tr>
  <tr><td>Grading cost</td><td>#10 has about 120 ft of relief; five others 44 to 58 ft.</td><td>A civil engineer's desktop opinion using county 2-ft contours before an LOI.</td></tr>
  <tr><td>Richland and Spartanburg verification</td><td>118 viable listings there are unchecked.</td><td>Read Richland County's land development code (GC, M-1); get parcel data (SCDOT statewide token or a county purchase).</td></tr>
  <tr><td>Demand around each site</td><td>Rooftops, household growth and nearby small-business counts.</td><td>A free Census API key would add tract demographics to each page; CoStar demographics can also be exported.</td></tr>
  <tr><td>Competition</td><td>Self-storage and small-bay flex nearby (storage sits beside #10 and #13).</td><td>CoStar self-storage and flex inventory within 3 miles of each finalist.</td></tr>
  <tr><td>Seller pricing</td><td>Several asks are multiples of recent purchases (#5, #6, #3).</td><td>Your owner and broker outreach.</td></tr>
  </tbody></table>
  <h3>How the numbers were made</h3>
  <ul class="small">
    <li>Parcels, zoning map, town limits, sewer and water mains, contours and building footprints: Lexington County and Greenville County GIS, read live on {today}. Wetlands: USFWS National Wetlands Inventory. Flood: county FEMA flood layers.</li>
    <li>Use permission: Lexington County Zoning Ordinance 26-03 (June 23, 2026), Sec. 21.31, 22.02 and 23.60; Greenville County Zoning Ordinance amended through October 6, 2026, Table 6.1; City of Simpsonville and City of Greer codes.</li>
    <li>Buildable SF: 50 ft deep buildings of about 1,000 SF units facing an 18 ft stall + 24 ft aisle + 18 ft stall parking court; each code's setbacks; 75 ft (Trade Enterprises) next to houses and Restrictive districts in Lexington County; 12% of the site held for detention; no building over 12,000 SF.</li>
    <li>Land $/buildable SF: asking price divided by the test-fit, capped at 60K SF. Benchmark: $500K per acre at 0.30 FAR.</li>
  </ul>
  <div class="foot">Prepared with Claude. Contains CoStar data under the firm's license.</div>
</section>
</body></html>"""
    out_html = outdir / "top20.html"
    out_html.write_text(doc)
    import subprocess
    subprocess.run(["node", str(Path(__file__).with_name("print_pdf.js")), str(out_html.resolve()),
                    str((outdir / "MicroFlex_Top20_Sites.pdf").resolve())], check=True)
    print("wrote", outdir / "MicroFlex_Top20_Sites.pdf")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
