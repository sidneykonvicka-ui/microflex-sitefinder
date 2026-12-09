"""Build the CoStar screen workbook from data/costar/analysis.csv and data/costar/testfit.json.

Usage: python src/costar_workbook.py inbox/MicroFlex_CoStar_screen_<date>.xlsx
The workbook holds CoStar-derived data: it is written to inbox/ (git-ignored), not to the repo.
"""
import json, sys
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

A = pd.read_csv("data/costar/analysis.csv")
A["phone"] = A["phone"].map(lambda v: str(int(v)) if pd.notna(v) else "")
TF = {r["parcel"]: r for r in json.load(open("data/costar/testfit.json"))}

# Curated read of each shortlisted site (aerials, neighbors and test-fits reviewed 2026-12-09).
NOTES = {
    10108031: (1, "Cheapest land per buildable foot among the clean Lexington sites; 6.5 ac lets you buy ~4 ac or phase. Stale listing (1,154 days).",
               "Irregular shape with a narrow frontage on Sunset Blvd; Public Storage across the street and a storage ground-lease site at 5150 Sunset.",
               "Will the seller split off ~4 ac, and where does the driveway meet Sunset Blvd (SCDOT)?"),
    13968182: (2, "Cleared field directly behind a gas station, fast food and retail on the corridor; townhomes to the south. The behind-retail pattern.",
               "$2.75M for 5.95 ac; no public-street frontage in the parcel data (access by Bo Tire Way); houses and RD land on the south and west trigger 75 ft setbacks.",
               "Confirm legal access on Bo Tire Way and whether the seller will sell ~4 ac."),
    8904802:  (3, "Wooded rectangle with 1,200 ft of US-378 frontage, county ID, town sewer and water at the edge; 48K SF fits.",
               "Tree clearing and one house nearby; corridor is more rural west of town.", "Price per acre is $280K: ask what the seller would take for all 4.28 ac."),
    16884238: (4, "Greenville County I-1 (flex permitted by right) at $134K/ac; 6.7 ac fits ~83K SF in the Greer/Taylors industrial area.",
               "Flag lot: only ~36 ft of street frontage; owner is a radio company and the aerial shows a structure mid-site, likely a tower base; houses to the west.",
               "Is there an active radio tower or guy-wire easement? If yes, pass."),
    1348686:  (5, "The Industrial Dr parcel from the pilot is listed at $980K ($233K/ac); compact, next to new flex buildings.",
               "Inside the Town of Lexington: town code governs and has not been read.", "Call the Town of Lexington planning office: is small-bay flex allowed in this district?"),
    22042135: (6, "6.8 ac of county ID among subdivisions and apartments: strong rooftops.",
               "Two CoStar listings for the same parcel ($2.03M and $4.47M); parcel is split in two pieces; 19 houses within 150 ft.",
               "Which price and which portion is actually offered?"),
    7370523:  (7, "Signalized corner on US-378 next to a contractor yard; partly cleared.",
               "$459K/ac and only ~36K SF fits, so land is ~$42 per buildable SF.", "Would the seller take less? The 2022 purchase was $595K."),
    12308974: (8, "Listed 4.17 ac on S Lake Dr (arterial) and New Orangeburg Rd; county ID.",
               "No sewer main within 250 ft in the county layer; houses within 150 ft; listed 1,967 days.", "Where is the nearest sewer main and who serves it?"),
    22810864: (9, "County ID at $350K; joint municipal sewer (JMWSC) within 250 ft; new listing (35 days).",
               "Only ~33K SF fits after 75 ft setbacks to the houses next door.", "Would the neighbor buffers shrink with existing woods (50% reduction for total screening)?"),
    12777094: (10, "Unzoned county land (no zoning use limits) with Metro sewer district; ~46K SF fits.",
               "Unpriced; long, narrow wooded strip near Piedmont industrial area with thin household demand.", "Ask for price; check sewer line location."),
}


def land_per_sf(price, fit):
    if not price or not fit: return None
    return round(price / min(fit, 60000), 2)


def main(out):
    wb = Workbook()
    hdr_fill = PatternFill("solid", fgColor="14202B"); hdr_font = Font(color="FFFFFF", bold=True)

    def sheet(ws, df, widths=None):
        ws.append(list(df.columns))
        for row in df.itertuples(index=False):
            ws.append([None if (isinstance(v, float) and pd.isna(v)) else v for v in row])
        for c in ws[1]:
            c.fill, c.font = hdr_fill, hdr_font; c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "B2"; ws.auto_filter.ref = ws.dimensions
        for i, col in enumerate(df.columns, 1):
            w = (widths or {}).get(col) or min(45, max(10, int(df[col].astype(str).str.len().quantile(0.9)) + 2 if len(df) else 12))
            ws.column_dimensions[get_column_letter(i)].width = w
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
                if isinstance(c.value, str) and c.value.startswith("https://"):
                    c.hyperlink = c.value; c.value = "map"; c.font = Font(color="0B4F8A", underline="single")

    # 1. Shortlist
    rows = []
    for cid, (rank, why, risk, nxt) in sorted(NOTES.items(), key=lambda kv: kv[1][0]):
        r = A[A.costar_id == cid].iloc[0]
        pid = str(r.parcel_ids).split(";")[0].strip()
        tf = TF.get(pid, {})
        rows.append({"Rank": rank, "Address": r.address, "City": r.city, "Submarket": r.submarket, "County": r.county,
                     "Parcel": r.parcel_ids, "CoStar ID": cid, "Listed acres": r.listing_acres, "Asking price": r.price,
                     "$/acre": r.price_per_acre, "Zoning (map)": r.zoning_map, "Jurisdiction": r.jurisdiction,
                     "Use permission": r.use_note, "Test-fit SF": tf.get("fit_sf"),
                     "Land $/rentable SF (fit, max 60K)": land_per_sf(r.price, tf.get("fit_sf")),
                     "Sewer / water evidence": (f"sewer: {r.sewer_250ft}" if isinstance(r.sewer_250ft, str) and r.sewer_250ft else
                                                (r.sewer_district if isinstance(r.sewer_district, str) and r.sewer_district else "none found")),
                     "Flood + wetland share": round((r.sfha_share or 0) + (r.nwi_share or 0), 3),
                     "Days on market": r.days_on_market, "Broker": r.broker, "Contact": r.contact, "Phone": r.phone,
                     "Why it's here": why, "What could kill it": risk, "Verify first": nxt, "Map": r["map"]})
    sheet(wb.active, pd.DataFrame(rows), {"Why it's here": 50, "What could kill it": 50, "Verify first": 40, "Use permission": 34})
    wb.active.title = "Shortlist"

    # 2. All Lexington + Greenville listings, screened
    lg = A[A.county.isin(["Lexington", "Greenville"])].copy()
    lg["fit_sf"] = lg.parcel_ids.astype(str).str.split(";").str[0].str.strip().map(lambda p: TF.get(p, {}).get("fit_sf"))
    cols = ["tier", "reasons", "address", "city", "submarket", "county", "parcel_ids", "listing_acres", "gis_acres",
            "acreage_note", "price", "price_per_acre", "listed_zoning", "zoning_map", "jurisdiction", "use_verdict", "use_note",
            "built_sf", "sfha_share", "nwi_share", "usable_acres_est", "sewer_250ft", "water_250ft", "sewer_district",
            "compactness", "fit_sf", "status", "days_on_market", "owners", "broker", "contact", "phone", "costar_id", "map"]
    lg = lg.sort_values(["tier", "price_per_acre"])[cols]
    sheet(wb.create_sheet("Lex-Gvl screened"), lg, {"reasons": 55, "use_note": 40, "owners": 30})

    # 3. Other counties: listing-only
    target = {"Northeast Columbia", "Dutch Fork/Irmo", "St Andrews", "North Columbia", "Southeast Columbia",
              "North Side/Rt 9 Corridor", "Rt 290 Corridor", "Rt 101 Corridor", "Lower Spartanburg County", "West Side",
              "Powdersville/Easley"}
    oc = A[~A.county.isin(["Lexington", "Greenville"])].copy()
    oc["target_submarket"] = oc.submarket.isin(target)
    oc = oc.sort_values(["target_submarket", "county", "submarket", "price"], ascending=[False, True, True, True])
    sheet(wb.create_sheet("Other counties"), oc[["target_submarket", "tier", "reasons", "address", "city", "submarket", "county",
                                                 "name", "name_acres", "price", "price_per_acre", "listed_zoning", "pmin", "pmax",
                                                 "status", "days_on_market", "broker", "contact", "phone", "costar_id", "map"]],
          {"name": 40, "reasons": 30})

    # 4. Market stats
    s = A[(A.status == "Y") & A.price.notna() & A.listing_acres.between(1, 15)].copy()
    st = (s.groupby(["market", "submarket"]).agg(listings=("price", "size"), median_acres=("listing_acres", "median"),
                                                   median_price_per_acre=("price_per_acre", "median"),
                                                   p25_price_per_acre=("price_per_acre", lambda x: x.quantile(0.25)),
                                                   p75_price_per_acre=("price_per_acre", lambda x: x.quantile(0.75)))
          .reset_index().sort_values(["market", "median_price_per_acre"]))
    st[["median_price_per_acre", "p25_price_per_acre", "p75_price_per_acre"]] = st[["median_price_per_acre", "p25_price_per_acre", "p75_price_per_acre"]].round(-3)
    dom = (A[A.status == "Y"].groupby("market").agg(active=("days_on_market", "size"), median_days=("days_on_market", "median"),
                                                    over_2_years=("days_on_market", lambda x: int((x > 730).sum()))).reset_index())
    ws = wb.create_sheet("Market stats")
    sheet(ws, st)
    ws.append([]); ws.append(["Days on market (active listings)"])
    for row in [list(dom.columns)] + dom.values.tolist(): ws.append(row)

    # 5. Method
    ws = wb.create_sheet("Method")
    for line in [
        "Source: CoStar land export (431 listings, Columbia, Greenville and Spartanburg markets), screened 9 Dec 2026.",
        "Lexington and Greenville listings were matched to county parcels (CoStar parcel numbers; multi-parcel listings = parcels in CoStar's Min-Max range within 800 ft of the pin).",
        "Zoning district = official zoning map layer, not the parcel record or the listing; municipal limits from county GIS.",
        "Use permission = rules read from Lexington County Ord. 26-03, Greenville County Zoning Ordinance (to 10/6/2026), Simpsonville and Greer codes. Town of Lexington, City of Greenville, Mauldin, Cayce, West Columbia: not read.",
        "Tier A = fits every screen; B = one fixable or unknown issue; C = fails a hard screen; L = listing-only (no county parcel service: Richland, Spartanburg, others).",
        "Acreage for listing-only counties comes from the listing name when stated; re-export with CoStar's 'Land Area (AC)' column to screen them on size and price.",
        "Test-fit: 50-ft-deep buildings of ~1,000 SF units facing a parking court; code setbacks; 75 ft (Trade Enterprises 'R' setback) next to houses and Restrictive districts in Lexington County; 12% held for detention.",
        "Availability, price and willingness to sell are as CoStar reports them (broker claims). This workbook contains licensed CoStar data: keep it within your license.",
    ]:
        ws.append([line])
    ws.column_dimensions["A"].width = 160
    wb.save(out); print("saved", out)


if __name__ == "__main__":
    main(sys.argv[1])
