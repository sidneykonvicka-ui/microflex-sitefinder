"""Excel of viable CoStar listings (from src/viable.py output). Usage:
python src/viable_workbook.py data/costar/b inbox/MicroFlex_viable_sites_<date>.xlsx
"""
import sys
from pathlib import Path
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

TARGET = {"Northeast Columbia", "Dutch Fork/Irmo", "St Andrews", "North Columbia", "Southeast Columbia", "Forest Acres",
          "North Side/Rt 9 Corridor", "Rt 290 Corridor", "Rt 101 Corridor", "Lower Spartanburg County", "West Side"}
BLOCKING = ("not read", "not in rules", "under 35K", "special exception", "no sewer", "not in a sewer", "flood/wetland", "SF of buildings", "just under",
            "carve-out", "not matched", "assemblage", "may not allow")
GROUPS = {1: "1 Checked against county records: no open zoning, utility or site questions",
          2: "2 Checked against county records: open questions listed",
          3: "3 Listing only, target submarket (Richland / Spartanburg): parcel not checked",
          4: "4 Listing only, outlying area: parcel not checked"}


REVIEW = {  # from aerial and neighbor review, 9 Dec 2026
    16884238: "Flag lot (~36 ft of street frontage); owner is a radio company and the aerial shows a structure mid-site, likely a tower. Confirm before anything else.",
    10108031: "Irregular shape, narrow frontage on Sunset; Public Storage across the street and a storage ground-lease site at 5150 Sunset. 6.5 ac: ask about ~4 ac.",
    13968182: "Cleared field directly behind gas, fast food and retail; townhomes south. No public-street frontage in parcel data: confirm access via Bo Tire Way.",
    8904802: "Wooded rectangle, 1,200 ft of US-378 frontage; one house nearby.",
    7370523: "Signalized corner next to a contractor yard; only ~36K SF fits, so land runs ~$42 per buildable SF. Bought for $595K in 2022.",
    1348686: "Inside the Town of Lexington: ask the town whether small-bay flex is allowed. Next to new flex buildings.",
    12308974: "Houses within 150 ft; no sewer main within 250 ft in county data.",
    22810864: "New listing; joint municipal sewer nearby; houses next door limit it to ~33K SF.",
}


def group(r):
    if r["county"] in ("Lexington", "Greenville") and pd.notna(r.get("gis_acres")):
        f = str(r.get("flags") or "")
        return 2 if any(b in f for b in BLOCKING) else 1
    return 3 if r["submarket"] in TARGET else 4


def main(folder, out):
    folder = Path(folder)
    k = pd.read_csv(folder / "viable.csv"); g = pd.read_csv(folder / "removed.csv")
    for df in (k, g):
        df["phone"] = df["phone"].map(lambda v: str(int(v)) if pd.notna(v) else "")
    k["grp"] = k.apply(group, axis=1)
    # carve-outs: scale the whole-parcel fit to the listed acreage
    scale = (k.listing_acres / k.gis_acres).where(k.gis_acres > k.listing_acres * 1.25, 1.0)
    k["fit_est"] = (k.fit_sf * scale).round(-2)
    k["land_per_sf"] = (k.price / k.fit_est.clip(upper=60000)).round(2)
    small = (k.fit_est < 35000) & ~k["flags"].fillna("").str.contains("just under")
    k.loc[small, "flags"] = k.loc[small, "flags"].fillna("").map(lambda f: (f + "; " if f else "")) + \
        k.loc[small, "fit_est"].map(lambda v: f"~{int(v):,} SF on the listed acres (under 35K)")
    k["grp"] = k.apply(group, axis=1)
    k["sewer"] = k.apply(lambda r: (f"main within 250 ft: {r.sewer_250ft}" if isinstance(r.sewer_250ft, str) and r.sewer_250ft
                                    else (f"district: {r.sewer_district}" if isinstance(r.get("sewer_district"), str) and r.get("sewer_district")
                                          else ("not checked" if r.grp >= 3 else "none found"))), axis=1)
    k["floodwet"] = (k.sfha_share.fillna(0) + k.nwi_share.fillna(0)).where(k.grp <= 2)
    k["review"] = k.costar_id.map(REVIEW)
    k["use"] = k.apply(lambda r: r.use_note if r.grp <= 2 else "not checked", axis=1)
    k = k.sort_values(["grp", "price_per_acre"], na_position="last")
    cols = {"grp": "Group", "address": "Address", "city": "City", "county": "County", "submarket": "Submarket",
            "parcel_ids": "Parcel(s)", "costar_id": "CoStar ID", "costar_acres": "Acres (CoStar)", "gis_acres": "Acres (county)",
            "price": "Asking price", "price_per_acre": "$/acre", "listed_zoning": "Zoning (listing)", "zoning_map": "Zoning (county map)",
            "jurisdiction": "Jurisdiction", "use": "Use allowed?", "fit_est": "Est. buildable SF (code test-fit)",
            "land_per_sf": "Land $ per buildable SF (max 60K)", "sewer": "Sewer evidence", "floodwet": "Flood + wetland share",
            "days_on_market": "Days on market", "flags": "Open questions", "review": "Reviewer notes (aerial)", "broker": "Broker", "contact": "Contact",
            "phone": "Phone", "map": "Map"}
    out_df = k[list(cols)].rename(columns=cols)
    out_df["Group"] = out_df["Group"].map(GROUPS)

    wb = Workbook(); hdr = PatternFill("solid", fgColor="14202B")
    fills = {1: "E3F1E6", 2: "FFF6D6", 3: "EAF1FA", 4: "F2F2F2"}

    def write(ws, df, widths, grp_col=None):
        ws.append(list(df.columns))
        for c in ws[1]:
            c.fill = hdr; c.font = Font(color="FFFFFF", bold=True); c.alignment = Alignment(wrap_text=True, vertical="top")
        for row in df.itertuples(index=False):
            ws.append([None if (isinstance(v, float) and pd.isna(v)) else v for v in row])
        for i, col in enumerate(df.columns, 1):
            ws.column_dimensions[get_column_letter(i)].width = widths.get(col, 14)
        money = {"Asking price", "$/acre", "Land $ per buildable SF (max 60K)"}
        for row in ws.iter_rows(min_row=2):
            gnum = int(str(row[0].value)[0]) if grp_col and row[0].value else None
            for c, col in zip(row, df.columns):
                c.alignment = Alignment(wrap_text=True, vertical="top")
                if gnum: c.fill = PatternFill("solid", fgColor=fills[gnum])
                if col in money and isinstance(c.value, (int, float)): c.number_format = "$#,##0" if col != "Land $ per buildable SF (max 60K)" else "$#,##0.00"
                if col == "Est. buildable SF (code test-fit)" and isinstance(c.value, (int, float)): c.number_format = "#,##0"
                if col == "Flood + wetland share" and isinstance(c.value, (int, float)): c.number_format = "0%"
                if isinstance(c.value, str) and c.value.startswith("https://"):
                    c.hyperlink = c.value; c.value = "map"; c.font = Font(color="0B4F8A", underline="single")
        ws.freeze_panes = "C2"; ws.auto_filter.ref = ws.dimensions

    ws = wb.active; ws.title = "Viable sites"
    write(ws, out_df, {"Group": 30, "Address": 26, "City": 14, "Submarket": 18, "Parcel(s)": 18, "Use allowed?": 30,
                       "Open questions": 55, "Reviewer notes (aerial)": 50, "Broker": 24, "Contact": 16, "Jurisdiction": 22, "Sewer evidence": 24}, grp_col=True)

    rm = g[["address", "city", "county", "submarket", "costar_acres", "price", "price_per_acre", "dropped_because", "costar_id"]]
    rm.columns = ["Address", "City", "County", "Submarket", "Acres (CoStar)", "Asking price", "$/acre", "Removed because", "CoStar ID"]
    write(wb.create_sheet("Removed (for reference)"), rm.sort_values(["County", "Removed because"]),
          {"Address": 26, "Submarket": 18, "Removed because": 60})

    ws = wb.create_sheet("How to read this")
    for line in [
        f"{len(k)} of {len(k) + len(g)} listings kept. Rule: drop only on a definite fail; when unsure, keep and list the open question.",
        "Group 1 (green): Lexington or Greenville listings checked against county parcel, zoning-map, town-limit, flood, wetland, building and sewer data; use allowed by the code; nothing open.",
        "Group 2 (yellow): checked the same way, with open questions in the 'Open questions' column (town code not read, sewer not found, carve-out, special exception, etc.).",
        "Group 3 (blue): Richland and Spartanburg listings in the growth submarkets. No public parcel service, so only CoStar's acreage, price and zoning are known.",
        "Group 4 (grey): listing-only, outlying counties or submarkets.",
        "Removed: not for sale per CoStar; under 2.3 or over 15 ac; over $800K/ac; and for checked listings, use not allowed, >3,000 SF of buildings, >35% flood/wetland, <2.3 usable ac, or <30,000 SF buildable.",
        "Est. buildable SF: 50-ft-deep buildings of ~1,000 SF units facing a parking court, the code's setbacks (75 ft next to houses and Restrictive districts in Lexington County), 12% for detention. Carve-outs scaled to the listed acres. Estimate only.",
        "Zoning rules read: Lexington County Ord. 26-03; Greenville County Zoning Ordinance (to 10/6/2026); Simpsonville; Greer UDO. Not read: Town of Lexington, Cayce, West Columbia, Springdale, City of Greenville, Mauldin, Richland County, Spartanburg.",
        "Contains licensed CoStar data (prices, brokers, contacts). Keep within your CoStar license.",
    ]:
        ws.append([line])
    ws.column_dimensions["A"].width = 170
    wb.save(out)
    print("saved", out, "| groups:", k.grp.value_counts().sort_index().to_dict())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
