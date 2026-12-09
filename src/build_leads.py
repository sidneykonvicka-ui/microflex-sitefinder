"""Write data/leads.json (pilot leads, every fact tagged with source, date and evidence class)
and seed decisions. Run: python src/build_leads.py && python src/state.py data/leads.json"""
import json
from pathlib import Path
RUN = "2026-12-09"
LEX = "Lexington County GIS (maps.lex-co.com)"
GVL = "Greenville County GIS (gcgis.org)"
NWI = "USFWS NWI wetlands service"
FEMA = "County SFHA flood layer"
V, B, I, U = "verified", "broker_claim", "inference", "unknown"

def o(field, value, source, date, ev): return dict(field=field, value=value, source=source, source_date=date, evidence=ev)
def gis(src, **kw): return [o(k, v, src, RUN, V) for k, v in kw.items()]

def site(county, pid, market, addr, obs): return dict(county=county, parcel_id=pid, market=market, address=addr, run_date=RUN, observations=obs)
UNK = lambda: [o("availability", "unknown", "no listing found", RUN, U), o("asking_price", "unknown", "no listing found", RUN, U)]

leads = [
 site("lexington", "005424-01-008", "Columbia", "834 S Lake Dr, Lexington", gis(LEX, zoning="ID", acres_record=3.78, acres_gis=3.76,
      owner="HOOK ANITA KAYE ETALS", prop_type="Legal res in commercial zoned area", sewer_250ft="Town of Lexington", water_250ft="Town of Lexington")
   + [o("sfha_share", 0, FEMA, RUN, V), o("nwi_share", 0, NWI, RUN, V), o("relief_ft", 10, "county contours", RUN, V),
      o("status", "listed (Trinity Partners, unpriced)", "crexi.com/properties/2140667", RUN, B),
      o("asking_price", 1200000, "crexi.com/properties/1526840 (older listing)", None, B),
      o("zoning", "Commercial", "loopnet.ca/Listing/834-S-Lake-Dr-Lexington-SC/37271210", None, B),
      o("traffic_vpd", 23800, "listing", None, B)]),
 site("lexington", "005498-05-002", "Columbia", "Industrial Blvd at SC-6 / I-20 Exit 55, Lexington", gis(LEX, zoning="ID", acres_record=4.08, acres_gis=4.2,
      owner="KRUT PROPERTIES LLC", last_sale="2022-08-04 $190,000", sewer_250ft="Town of Lexington", water_250ft="Town of Lexington")
   + [o("sfha_share", 0, FEMA, RUN, V), o("relief_ft", 16, "county contours", RUN, V)] + UNK()),
 site("lexington", "005498-05-003", "Columbia", "153 Industrial Blvd, Lexington", gis(LEX, zoning="ID", acres_record=4.38, acres_gis=4.32,
      owner="QUEEN STREET LLC", last_sale="2018-10-17 $200,000", sewer_250ft="Town of Lexington", water_250ft="Town of Lexington")
   + [o("sfha_share", 0, FEMA, RUN, V), o("relief_ft", 22, "county contours", RUN, V)] + UNK()),
 site("lexington", "005596-02-037", "Columbia", "Dooley Rd at US-1 / I-20 Exit 58, Lexington", gis(LEX, zoning="ID", acres_record=4.24, acres_gis=4.12,
      owner="HARMAN PAUL E ETALS", last_sale="2022 $5 (non-arm's-length)", sewer_250ft="Town of Lexington", water_250ft="Town of Lexington")
   + [o("sfha_share", 0, FEMA, RUN, V), o("relief_ft", 6, "county contours", RUN, V)] + UNK()),
 site("lexington", "004498-03-067", "Columbia", "Cedar Rd / Augusta Hwy (US-1), Lexington", gis(LEX, zoning="ID", acres_record=3.2, acres_gis=3.16,
      owner="MATHIAS F TILLMAN III", sewer_250ft="Town of Lexington", water_250ft="Town of Lexington")
   + [o("sfha_share", 0, FEMA, RUN, V), o("relief_ft", 10, "county contours", RUN, V)] + UNK()),
 site("greenville", "0319000101100", "Greenville-Spartanburg", "Richardson St (Park 276 East), Simpsonville", gis(GVL, zoning="B-I (City of Simpsonville)", acres_gis=3.0,
      owner="DJD SOUTHEAST REAL ESTATE HOLDINGS", last_sale="2024-06-12 $425,000")
   + [o("sfha_share", 0, FEMA, RUN, V), o("nwi_share", 0, NWI, RUN, V), o("relief_ft", 24, "county contours", RUN, V),
      o("sewer", "City of Simpsonville sewer district (no line-level data)", GVL, RUN, I)] + UNK()),
 site("greenville", "0547030100149", "Greenville-Spartanburg", "1465 Woodruff Rd, Greenville", gis(GVL, zoning="C-3", acres_gis=3.37,
      owner="JCW GREENVILLE PLASMA LLC", last_sale="2017-02-28 $1,800,000")
   + [o("sfha_share", 0, FEMA, RUN, V), o("nwi_share", 0, NWI, RUN, V),
      o("status", "listed", "crexi.com/properties/2009417", "2026-06-13", B),
      o("asking_price", 1945000, "crexi.com/properties/2009417", "2026-06-13", B),
      o("sewer", "Metro sewer subdistrict (no line-level data)", GVL, RUN, I)]),
 site("greenville", "0530030100200", "Greenville-Spartanburg", "2691 E Phillips Rd, Greer (listed as 2961)", gis(GVL, zoning="ML (City of Greer)", acres_gis=3.32,
      owner="JCMA HOLDINGS LLC", last_sale="2026-04-24 $5 from WENKER INC")
   + [o("sfha_share", 0, FEMA, RUN, V), o("nwi_share", 0.048, NWI, RUN, V), o("relief_ft", 44, "county contours", RUN, V),
      o("status", "listed", "showcase.com/2961-e-phillips-rd-greer-sc-29650/36517267", None, B),
      o("status", "likely transferred off market (deed 2026-04-24)", GVL, RUN, I),
      o("asking_price", 432000, "showcase.com listing", None, B),
      o("approvals", "site plan approval for 35,000 SF building", "listing (Lee & Associates)", None, B)]),
 site("greenville", "0530050101601", "Greenville-Spartanburg", "207 Shelter Dr, Greer", gis(GVL, zoning="I-1", acres_record=3.8, acres_gis=4.96,
      owner="JJS PROPERTY GROUP LLC", last_sale="2022-06-02 $535,000")
   + [o("sfha_share", 0, FEMA, RUN, V), o("relief_ft", 32, "county contours", RUN, V)] + UNK()),
 site("greenville", "0530070100900", "Greenville-Spartanburg", "47 Pelham Davis Cir, Greenville", gis(GVL, zoning="I-1", acres_gis=3.37,
      owner="TRANSPORTATION ON DEMAND INC", last_sale="2024-09 $74,750")
   + [o("sfha_share", 0.43, FEMA, RUN, V),
      o("asking_price", 260000, "commercialsearch.com 47-pelham-davis-circle", "2026-04-27", B),
      o("asking_price", 210000, "commercialcafe.com 47-pelham-davis-circle", "2026-06-17", B)]),
 site("lexington", "005200-01-001", "Columbia", "2535 Augusta Hwy, Lexington", gis(LEX, zoning="RD", acres_record=3.03)
   + [o("zoning", "ID", "crexi.com/properties/776356", None, B), o("acres_record", 3.23, "crexi.com/properties/776356", None, B),
      o("asking_price", 1500000, "crexi.com/properties/776356", None, B)]),
]
decisions = [
 ("greenville:0530070100900", "pass", "43% in SFHA; usable ~1.9 ac", "adjacent parcels assemble to >3 usable ac"),
 ("lexington:005200-01-001", "pass", "County zoning RD vs listing ID; improved residential", "county confirms rezoning to ID/C"),
 ("greenville:0530030100200", "watch", "Listing likely stale after Apr 2026 deed", "new owner lists it or broker confirms availability"),
]
Path("data/leads.json").write_text(json.dumps(leads, indent=1))
if __name__ == "__main__":
    import sys; sys.path.insert(0, "src"); import state
    con = state.load_pilot("data/leads.json")
    for sid, d, r, rv in decisions:
        con.execute("INSERT INTO decision VALUES (?,?,?,?,?,?)", (sid, RUN, d, r, rv, "pilot"))
    con.commit()
    print(len(leads), "sites;", con.execute("select count(*) from observation").fetchone()[0], "observations")
    for row in state.conflicts(con): print("CONFLICT", row)
