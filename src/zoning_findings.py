"""Record use-permission findings (read from each adopted code on 2026-12-09) in the observation store."""
import sys; sys.path.insert(0, "src"); import state
RUN = "2026-12-09"
LEXO = "Lexington County Zoning Ordinance 26-03 (6/23/2026), Sec. 21.31 + 22.02"
GVLO = "Greenville County Zoning Ordinance, amended through 10/6/2026, Table 6.1"
SIMO = "City of Simpsonville Zoning Ordinance (Dec 2024 print), Sec. 2.10 + use table"
GRO = "City of Greer UDO (adopted 11/28/2023, Sept 2025 ed.), Sec. 2.2.4 + use table"
LEXG = "Lexington County GIS (zoning, municipal limits, road class)"
F = [
 ("greenville:0319000101100", "use_permission", "B-I: Construction Service, Warehousing, Wholesaling, Manufacturing permitted; purpose names flex space", SIMO),
 ("lexington:005424-01-008", "use_permission", "ID: Construction Services, Trade Enterprises, Repair, Mfg (Limited), Transport & Warehousing permitted by right", LEXO),
 ("lexington:005424-01-008", "jurisdiction", "unincorporated (0% in Town of Lexington); 100% ID on zoning map", LEXG),
 ("lexington:005424-01-008", "access_class", "S Lake Dr arterial; Vera Rd local (both allowed)", LEXG),
 ("lexington:005498-05-003", "use_permission", "ID: permitted by right; Industrial Dr arterial", LEXO),
 ("lexington:005498-05-002", "jurisdiction", "100% inside Town of Lexington; county ID attribute is stale; town code governs", LEXG),
 ("lexington:005596-02-037", "use_permission", "ID (97%): permitted by right; Dooley Rd collector", LEXO),
 ("lexington:004498-03-067", "access_class", "no road within 143 ft (Cedar Rd collector 143 ft, Augusta Rd 190 ft); legal access unverified", LEXG),
 ("greenville:0547030100149", "use_permission", "C-3: 'Wholesaling, Warehousing, Flex Space, and Distribution' NOT permitted (S-1, I-1, I-2, BTD only); trade uses like Plumbing Business, Landscape Business permitted; C26 = Big Box Retail", GVLO),
 ("greenville:0530050101601", "use_permission", "I-1: 'Wholesaling, Warehousing, Flex Space, and Distribution' permitted", GVLO),
 ("greenville:0530030100200", "use_permission", "ML: Flex Facility = special exception; Light Industrial, Warehouse/Distribution, Wholesale permitted", GRO),
 ("lexington:007600-02-017", "zoning", "ID", "Lexington County GIS zoning map layer (100% ID)"),
 ("lexington:005200-01-001", "zoning", "ID", "Lexington County GIS zoning map layer (100% ID)"),
]
con = state.connect()
for sid, field, val, src in F:
    con.execute("INSERT OR IGNORE INTO site VALUES (?,?,?,?,?,?,?)", (sid, "", sid.split(":")[0], sid.split(":")[1], "", RUN, RUN))
    state.observe(con, sid, field, val, src, RUN, "verified", RUN)
con.execute("UPDATE decision SET decision='watch', reason='Zoning map shows ID (parcel attribute RD is stale); has a house; $464K/ac ask', revisit_if='broker confirms price and access off Augusta Hwy' WHERE site_id='lexington:005200-01-001'")
con.commit()
for r in state.conflicts(con): print("CONFLICT", r[0], r[1])
