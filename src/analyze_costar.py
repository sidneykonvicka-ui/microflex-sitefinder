"""Deep screen of a CoStar land export against county GIS and the zoning codes read so far.

Usage: python src/analyze_costar.py inbox/costar_YYYY-MM-DD.xlsx
Writes data/costar/analysis.csv (one row per listing, with tier and reasons) and data/costar/summary.json.

Lexington and Greenville listings are matched to county parcels (multi-parcel listings: every parcel whose
number falls between CoStar's Min and Max parcel numbers within ~0.5 mi of the pin) and screened for size,
zoning district (from the zoning map, not the parcel record), municipal limits, use permission, vacancy,
flood, wetlands and utilities. Other counties have no public parcel service here: acreage comes from the
listing name when stated, and those rows are marked listing-only.
"""
import json, math, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).parent))
from arcgis import geom, query  # noqa: E402

LEX = "https://maps.lex-co.com/agstserver/rest/services"
GVL = "https://www.gcgis.org/arcgis3/rest/services/GCGIA/GCGIA_FeatureAccess/FeatureServer"
NWI = "https://fwspublicservices.wim.usgs.gov/wetlandsmapservice/rest/services/Wetlands/MapServer/0"
FT = 1 / 364000
OUT = Path("data/costar"); OUT.mkdir(parents=True, exist_ok=True)

# ---- use-permission rules read from the adopted codes (Dec 2026) ----------------------------------------
# value: (verdict, note). verdict in: by_right, special_exception, rezoning, not_read
LEX_COUNTY = {  # Lexington County Zoning Ordinance 26-03, Sec. 21.31 (Construction Services, Trade Enterprises,
    # Transport & Warehousing (Limited), General Repair, Mfg (Limited), Business Offices)
    "ID": ("by_right", "County ID"), "C2": ("by_right", "County C2"), "LR": ("by_right", "County LR"),
    "RD": ("by_right", "County RD (rural; check neighbors for R buffers)"),
    "C1": ("rezoning", "County C1: Construction Services/Trade Enterprises not allowed"),
    "LC": ("rezoning", "County LC: not allowed"), "R1": ("rezoning", "residential"), "R2": ("rezoning", "residential"),
    "R3": ("rezoning", "residential"), "D": ("rezoning", "County D"), "RA": ("rezoning", "County RA"),
}
GVL_RULES = {  # (JCODE, district) -> verdict
    ("45045", "I-1"): ("by_right", "County I-1: Flex Space permitted"),
    ("45045", "I-2"): ("by_right", "County I-2: Flex Space permitted"),
    ("45045", "S-1"): ("by_right", "County S-1: Flex Space permitted"),
    ("45045", "BTD"): ("by_right", "County BTD: Flex Space permitted"),
    ("45045", "C-3"): ("rezoning", "County C-3: Flex Space not permitted (S-1/I-1/I-2/BTD only)"),
    ("45045", "C-2"): ("rezoning", "County C-2: Flex Space not permitted"),
    ("45045", "C-1"): ("rezoning", "County C-1: Flex Space not permitted"),
    ("66580", "B-I"): ("by_right", "Simpsonville B-I: flex space named in purpose"),
    ("30985", "ML"): ("special_exception", "Greer ML: Flex Facility is a special exception"),
    ("30985", "BT"): ("by_right", "Greer BT: Flex Facility permitted"),
    ("30985", "OP"): ("by_right", "Greer OP: Flex Facility permitted"),
    ("30985", "CG"): ("special_exception", "Greer CG: Flex Facility is a special exception"),
    ("30985", "CC"): ("special_exception", "Greer CC: Flex Facility is a special exception"),
    ("30985", "MD"): ("rezoning", "Greer MD: Flex Facility not permitted"),
    ("45045", "UNZONED"): ("by_right", "Unzoned county land: no zoning use limit (land development rules still apply)"),
    ("45045", "O-D"): ("rezoning", "County O-D: Flex Space not permitted"),
    ("66580", "B-G"): ("special_exception", "Simpsonville B-G: Construction Service by special exception; Warehousing/Manufacturing not allowed"),
}
GVL_JURIS = {"45045": "Greenville County", "30985": "City of Greer", "45115": "City of Mauldin",
             "66580": "City of Simpsonville", "27070": "City of Fountain Inn", "72430": "City of Travelers Rest",
             "30850": "City of Greenville"}


def num(v):
    if v is None or (isinstance(v, float) and math.isnan(v)): return None
    if isinstance(v, (int, float)): return float(v)
    s = re.sub(r"[^0-9.]", "", str(v)); return float(s) if s else None


ACRE_RX = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-\s*\d+(?:\.\d+)?\s*)?(?:\+/-|±)?\s*-?\s*(?:acres?|ac)\b", re.I)


def name_acres(*texts):
    for t in texts:
        if isinstance(t, str):
            m = ACRE_RX.search(t.replace("±", " "))
            if m: return float(m.group(1))
    return None


def lex_tms(s):
    d = re.sub(r"\D", "", str(s or ""))
    return f"{d[:6]}-{d[6:8]}-{d[8:11]}" if len(d) >= 11 else None


def gvl_pin(s):
    s = str(s or "").upper().strip()
    d = re.sub(r"[^0-9A-Z]", "", s)
    return d if len(d) >= 10 else None


def envj(g, pad=0):
    b = g.buffer(pad) if pad else g
    x0, y0, x1, y1 = b.bounds
    return json.dumps({"xmin": x0, "ymin": y0, "xmax": x1, "ymax": y1, "spatialReference": {"wkid": 4326}})


def ptj(lon, lat):
    return json.dumps({"x": lon, "y": lat, "spatialReference": {"wkid": 4326}})


def parcels_for(county, pmin, pmax, lat, lon):
    """Parcel features for a listing: exact id, id range near the pin, or the parcel under the pin."""
    url, key, norm = ((f"{LEX}/Property/MapServer/4", "TMS", lex_tms) if county == "Lexington"
                      else (f"{GVL}/10", "PIN", gvl_pin))
    a, b = norm(pmin), norm(pmax)
    feats = []
    if a and b and a != b:
        from shapely.geometry import Point
        box = Point(lon, lat).buffer(2600 * FT)
        feats = [f for f in query(url, where=f"{key}>='{a}' AND {key}<='{b}'", geometry=envj(box),
                                  geometry_type="esriGeometryEnvelope", out_fields="*")]
        feats = [f for f in feats if geom(f) is not None and geom(f).distance(Point(lon, lat)) < 800 * FT]
        if len(feats) > 6:  # range spans a subdivision: keep only the two named parcels
            feats = [f for f in feats if norm(f["properties"].get(key)) in (a, b)]
    elif a:
        feats = query(url, where=f"{key}='{a}'", out_fields="*")
    if not feats:
        feats = query(url, geometry=ptj(lon, lat), geometry_type="esriGeometryPoint", out_fields="*")
    return [f for f in feats if geom(f) is not None]


def share(g, feats, pred=lambda p: True):
    tot = sum(g.intersection(geom(f)).area for f in feats if geom(f) is not None and pred(f["properties"]))
    return round(tot / g.area, 3) if g.area else None


def near(layer, g, feet):
    b = g.buffer(feet * FT)
    hits = [f for f in query(layer, geometry=envj(b), geometry_type="esriGeometryEnvelope", out_fields="Provider")
            if geom(f) is not None and geom(f).intersects(b)]
    return sorted({(f["properties"].get("Provider") or "?") for f in hits})


def screen_parcels(county, feats):
    G = unary_union([geom(f) for f in feats]).buffer(0)
    pt = G.representative_point()
    sq = 364000 * 302000
    r = dict(parcel_ids="; ".join(str(f["properties"].get("TMS") or f["properties"].get("PIN")) for f in feats),
             parcel_count=len(feats), gis_acres=round(G.area * sq / 43560, 2),
             owners="; ".join(sorted({str(f["properties"].get("Owner") or f["properties"].get("OWNAM1") or "") for f in feats})),
             compactness=round(4 * math.pi * G.area / G.length ** 2, 2) if G.length else None)
    if county == "Lexington":
        r["record_zoning"] = "; ".join(sorted({str(f["properties"].get("Zoning")) for f in feats}))
        r["prop_type"] = "; ".join(sorted({str(f["properties"].get("PropTypeDesc")) for f in feats}))
        zs = {}
        for f in query(f"{LEX}/PlanZoning/MapServer/6", geometry=envj(G), geometry_type="esriGeometryEnvelope",
                       out_fields="NameAbbr"):
            if geom(f) is None: continue
            k = f["properties"].get("NameAbbr"); zs[k] = zs.get(k, 0) + G.intersection(geom(f)).area / G.area
        main = max(zs, key=zs.get) if zs else None
        r["zoning_map"] = main; r["zoning_shares"] = json.dumps({k: round(v, 2) for k, v in zs.items() if v > 0.02})
        town = [f for f in query(f"{LEX}/Municipalities/MapServer/1", geometry=envj(G), geometry_type="esriGeometryEnvelope",
                                 out_fields="NAME") if geom(f) is not None]
        muni = {}
        for f in town:
            muni[f["properties"]["NAME"]] = muni.get(f["properties"]["NAME"], 0) + G.intersection(geom(f)).area / G.area
        inside = {k: round(v, 2) for k, v in muni.items() if v > 0.5 and "unincorporated" not in k.lower()}
        r["jurisdiction"] = next(iter(inside), "Lexington County (unincorporated)")
        if inside:
            r["use_verdict"], r["use_note"] = "not_read", f"Inside {r['jurisdiction']}: municipal code governs, not read"
        else:
            r["use_verdict"], r["use_note"] = LEX_COUNTY.get(main, ("not_read", f"Zoning map value {main}: municipal or unread district"))
        fps = query(f"{LEX}/BuildingFootprints/MapServer/0", geometry=envj(G), geometry_type="esriGeometryEnvelope", out_fields="OBJECTID")
        r["built_sf"] = round(sum(G.intersection(geom(f)).area for f in fps if geom(f) is not None) * sq)
        fz = query(f"{LEX}/EnvironRec/MapServer/17", geometry=envj(G), geometry_type="esriGeometryEnvelope")
        r["sfha_share"] = share(G, fz, lambda a: str(a.get("FLD_ZONE") or a.get("ZONE") or a.get("Zone") or "").upper().startswith(("A", "V")))
        r["sewer_250ft"] = "; ".join(near(f"{LEX}/WaterSewer/MapServer/0", G, 250))
        r["water_250ft"] = "; ".join(near(f"{LEX}/WaterSewer/MapServer/1", G, 250))
    else:
        r["record_zoning"] = ""
        z = query(f"{GVL}/13", geometry=ptj(pt.x, pt.y), geometry_type="esriGeometryPoint", out_fields="ZONING,JCODE", return_geometry=False)
        zn, jc = (z[0]["properties"]["ZONING"], str(z[0]["properties"]["JCODE"])) if z else (None, None)
        r["zoning_map"] = zn; r["jurisdiction"] = GVL_JURIS.get(jc, f"JCODE {jc}")
        r["use_verdict"], r["use_note"] = GVL_RULES.get((jc, zn), ("not_read", f"{r['jurisdiction']} {zn}: not in rules"))
        if jc == "45045" and zn and zn.startswith(("R-", "R")) and (jc, zn) not in GVL_RULES:
            r["use_verdict"], r["use_note"] = "rezoning", f"County {zn}: residential"
        fps = query(f"{GVL}/7", geometry=envj(G), geometry_type="esriGeometryEnvelope", out_fields="OBJECTID")
        r["built_sf"] = round(sum(G.intersection(geom(f)).area for f in fps if geom(f) is not None) * 364000 * 299000)
        fz = query(f"{GVL}/41", geometry=envj(G), geometry_type="esriGeometryEnvelope", out_fields="SFHA_TF")
        r["sfha_share"] = share(G, fz, lambda a: a.get("SFHA_TF") == "T")
        sew = query(f"{GVL}/17", geometry=ptj(pt.x, pt.y), geometry_type="esriGeometryPoint", out_fields="SEWERDIST", return_geometry=False)
        r["sewer_250ft"] = ""; r["water_250ft"] = ""
        r["sewer_district"] = sew[0]["properties"]["SEWERDIST"] if sew else ""
        flu = query(f"{GVL}/21", geometry=ptj(pt.x, pt.y), geometry_type="esriGeometryPoint", out_fields="FLU", return_geometry=False)
        r["future_land_use"] = flu[0]["properties"]["FLU"] if flu else ""
    wet = query(NWI, geometry=envj(G), geometry_type="esriGeometryEnvelope", out_fields="WETLAND_TYPE")
    r["nwi_share"] = share(G, wet)
    r["usable_acres_est"] = round(r["gis_acres"] * (1 - min(1, (r["sfha_share"] or 0) + (r["nwi_share"] or 0))), 2)
    return r


def tier(r):
    """A = fits by the record; B = fits with one fixable issue; C = fails a hard screen; L = listing-only."""
    why = []
    ac = r.get("listing_acres") or r.get("gis_acres") or r.get("name_acres")
    ppa = r.get("price_per_acre")
    if r.get("status") == "N": why.append("not currently for sale (CoStar status N)")
    if r.get("county") not in ("Lexington", "Greenville"):
        if ac and not (2.5 <= ac <= 8): why.append(f"{ac} ac outside 2.5–8")
        if ppa and ppa > 800000: why.append(f"${ppa/1e3:.0f}K/ac")
        return ("C" if why else "L"), why
    if r.get("match_error"): return "L", [r["match_error"]]
    hard, soft = [], []
    if not ac or ac < 2.3: hard.append(f"{ac} ac (too small)")
    elif ac > 8.5: soft.append(f"{ac} ac (larger than needed: carve-out)")
    use = r.get("use_verdict")
    if use == "rezoning": hard.append(r.get("use_note"))
    elif use in ("special_exception", "not_read"): soft.append(r.get("use_note"))
    if (r.get("built_sf") or 0) > 3000: hard.append(f"{r['built_sf']:,} SF of buildings on site")
    elif (r.get("built_sf") or 0) > 1500: soft.append(f"{r['built_sf']:,} SF of buildings on site")
    con = (r.get("sfha_share") or 0) + (r.get("nwi_share") or 0)
    if con > 0.35: hard.append(f"{con:.0%} flood/wetland")
    elif con > 0.1: soft.append(f"{con:.0%} flood/wetland")
    if r.get("usable_acres_est") is not None and r["usable_acres_est"] < 2.3 and not r.get("acreage_note"):
        hard.append(f"{r['usable_acres_est']} usable ac")
    if r.get("acreage_note"): soft.append(r["acreage_note"])
    if r["county"] == "Lexington" and not r.get("sewer_250ft"): soft.append("no sewer main within 250 ft")
    if r["county"] == "Greenville" and not r.get("sewer_district"): soft.append("no sewer district")
    if (r.get("compactness") or 1) < 0.3: soft.append(f"irregular shape ({r['compactness']})")
    if ppa and ppa > 800000: hard.append(f"${ppa/1e3:.0f}K/ac")
    elif ppa and ppa > 500000: soft.append(f"${ppa/1e3:.0f}K/ac (over $500K screen)")
    if r.get("status") == "N": hard.append("not currently for sale")
    if hard: return "C", hard + soft
    return ("A" if not soft else "B"), soft


def main(path):
    df = pd.read_excel(path)
    global OUT
    if len(sys.argv) > 2: OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for _, x in df.iterrows():
        price = num(x.get("For Sale Price"))
        rows.append(dict(costar_id=int(x["PropertyID"]), address=x["Property Address"], name=x.get("Property Name"),
                         secondary_type=x.get("Secondary Type"), market=x["Market Name"], submarket=x["Submarket Name"],
                         city=x["City"], county=x["County Name"], lat=x["Latitude"], lon=x["Longitude"],
                         price=price, listed_zoning=x.get("Zoning") if isinstance(x.get("Zoning"), str) else "",
                         pmin=x.get("Parcel Number 1(Min)"), pmax=x.get("Parcel Number 2(Max)"),
                         status=x.get("For Sale Status"), days_on_market=num(x.get("Days On Market")),
                         last_sale_price=num(x.get("Last Sale Price")),
                         last_sale_date=str(x.get("Last Sale Date"))[:10] if pd.notna(x.get("Last Sale Date")) else "",
                         broker=x.get("Sales Company"), contact=x.get("Sales Contact"), phone=x.get("Sales Contact Phone"),
                         costar_acres=num(x.get("Land Area (AC)")),
                         name_acres=name_acres(x.get("Property Name"), x.get("Property Address"))))

    def work(r):
        if r["county"] in ("Lexington", "Greenville"):
            try:
                feats = parcels_for(r["county"], r["pmin"], r["pmax"], r["lat"], r["lon"])
                if feats: r.update(screen_parcels(r["county"], feats))
                else: r["match_error"] = "no county parcel at pin or parcel number"
            except Exception as e:  # noqa: BLE001
                r["match_error"] = f"GIS error: {e}"[:120]
        g, n = r.get("gis_acres"), (r.get("costar_acres") or r.get("name_acres"))
        r["acreage_note"] = ""
        if g and n and g > 1.25 * n:
            r["acreage_note"] = f"carve-out: listing {n} ac of {g} ac parcel(s)"
        elif g and n and n > 1.25 * g:
            r["acreage_note"] = f"listing {n} ac > matched parcels {g} ac (assemblage?)"
        r["listing_acres"] = n if (n and g and r["acreage_note"]) else (g or n)
        ac = r["listing_acres"]
        r["price_per_acre"] = round(r["price"] / ac) if r.get("price") and ac else None
        r["tier"], reasons = tier(r)
        r["reasons"] = "; ".join(x for x in reasons if x)
        r["map"] = f"https://www.google.com/maps/search/?api=1&query={r['lat']:.6f},{r['lon']:.6f}"
        return r

    with ThreadPoolExecutor(6) as ex:
        rows = list(ex.map(work, rows))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "analysis.csv", index=False)
    s = dict(listings=len(out), by_tier=out["tier"].value_counts().to_dict(),
             by_county=out["county"].value_counts().to_dict())
    (OUT / "summary.json").write_text(json.dumps(s, indent=1))
    print(json.dumps(s))


if __name__ == "__main__":
    main(sys.argv[1])
