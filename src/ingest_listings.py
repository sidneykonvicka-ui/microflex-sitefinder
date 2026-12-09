"""Import listing exports (CoStar, Crexi, LoopNet or a hand-made sheet) and match each row to a county parcel.

Usage:  python src/ingest_listings.py inbox/*.xlsx inbox/*.csv
Output: data/listings_matched.csv, plus observations in data/sites.db
        (listing fields as broker_claim, parcel facts from county GIS as verified).

Column names differ by source, so each field is found by a list of aliases (case and punctuation ignored).
Matching order: latitude/longitude -> parcel number -> geocoded address. Rows in counties without a parcel
service (Richland, Spartanburg) are kept as listing-only.
"""
import csv, json, re, sys
from datetime import date
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).parent))
import state

LEX = "https://maps.lex-co.com/agstserver/rest/services/Property/MapServer/4"
GVL = "https://www.gcgis.org/arcgis3/rest/services/GCGIA/GCGIA_FeatureAccess/FeatureServer/10"
GEOCODER = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
TODAY = date.today().isoformat()

ALIASES = {
    "address": ["propertyaddress", "address", "streetaddress", "address1", "propertystreet", "location"],
    "city": ["city", "propertycity"],
    "state": ["state", "propertystate", "st"],
    "zip": ["zip", "zipcode", "postalcode", "propertyzip"],
    "county": ["county", "countyname", "propertycounty"],
    "acres": ["landareaac", "landarea", "acres", "lotsizeacres", "totalacres", "acreage", "lotsize", "landacres", "sizeac"],
    "land_sf": ["landareasf", "lotsizesf", "landsf", "sitesf"],
    "price": ["forsaleprice", "askingprice", "price", "listprice", "saleprice", "salesprice"],
    "price_per_acre": ["priceperacland", "priceperac", "priceperacre", "pricepacre"],
    "zoning": ["zoning", "zoningcode", "zone"],
    "apn": ["parcelnumber1min", "parcelnumber", "parcelnumbers", "apn", "parcelid", "parcel", "tms", "pin", "taxid"],
    "lat": ["latitude", "lat"],
    "lon": ["longitude", "lon", "long", "lng"],
    "status": ["salestatus", "status", "listingstatus", "forsalestatus"],
    "updated": ["lastupdated", "updated", "dateupdated", "modifieddate", "lastmodified", "dateonmarket", "listeddate"],
    "days_on_market": ["daysonmarket", "dom"],
    "broker": ["salescompany", "listingbroker", "broker", "brokercompany", "listingcompany", "leasingcompany"],
    "contact": ["salescontact", "listingagent", "brokername", "agent", "contact"],
    "url": ["url", "link", "listingurl", "propertyurl"],
    "listing_id": ["propertyid", "costarid", "listingid", "id"],
    "name": ["propertyname", "name", "title"],
}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def read_rows(path):
    p = Path(path)
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl
        ws = openpyxl.load_workbook(p, read_only=True, data_only=True).active
        rows = list(ws.iter_rows(values_only=True))
        # header is the first row with at least three text cells (exports often have title rows above it)
        h = next(i for i, r in enumerate(rows) if sum(isinstance(c, str) and c.strip() != "" for c in r) >= 3)
        head = [str(c or "").strip() for c in rows[h]]
        return head, [dict(zip(head, r)) for r in rows[h + 1:] if any(c not in (None, "") for c in r)]
    with open(p, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        return rd.fieldnames, list(rd)


def map_columns(head):
    nh = {norm(h): h for h in head}
    m = {}
    for field, al in ALIASES.items():
        for a in al:
            if a in nh:
                m[field] = nh[a]; break
    return m


def num(v):
    if v in (None, ""): return None
    if isinstance(v, (int, float)): return float(v)
    s = re.sub(r"[^0-9.\-]", "", str(v))
    try: return float(s) if s not in ("", ".", "-") else None
    except ValueError: return None


def at_point(url, lat, lon, fields):
    p = dict(geometry=f"{lon},{lat}", geometryType="esriGeometryPoint", inSR=4326, spatialRel="esriSpatialRelIntersects",
             outFields=fields, returnGeometry="false", f="json")
    try:
        fs = requests.get(url + "/query", params=p, timeout=(15, 60)).json().get("features", [])
        return fs[0]["attributes"] if fs else None
    except Exception:
        return None


def near_point(url, lat, lon, fields, number, feet=250):
    """Parcels within `feet` of a geocoded point (geocoders often land in the street); prefer a street-number match."""
    p = dict(geometry=f"{lon},{lat}", geometryType="esriGeometryPoint", inSR=4326, spatialRel="esriSpatialRelIntersects",
             distance=feet, units="esriSRUnit_Foot", outFields=fields, returnGeometry="false", f="json")
    try:
        fs = [f["attributes"] for f in requests.get(url + "/query", params=p, timeout=(15, 60)).json().get("features", [])]
    except Exception:
        return None
    for a in fs:
        n = str(a.get("PropAddr_Num") or a.get("STRNUM") or "").strip()
        if number and n == number: return a
    return None


def by_id(url, key, pid, fields):
    p = dict(where=f"{key}='{pid}'", outFields=fields, returnGeometry="false", f="json")
    try:
        fs = requests.get(url + "/query", params=p, timeout=(15, 60)).json().get("features", [])
        return fs[0]["attributes"] if fs else None
    except Exception:
        return None


def geocode(addr):
    try:
        r = requests.get(GEOCODER, params=dict(address=addr, benchmark="Public_AR_Current", format="json"), timeout=30).json()
        m = r["result"]["addressMatches"]
        return (m[0]["coordinates"]["y"], m[0]["coordinates"]["x"]) if m else None
    except Exception:
        return None


LEX_F = "TMS,Owner,Acres,Zoning,PropTypeDesc,MktTotal,SaleDate,SalePrice,PropAddr_Num"
GVL_F = "PIN,OWNAM1,TACRES,LANDUSE,FAIRMKTVAL,SLPRICE,DEEDDATE,STRNUM,STREET"


def match(row):
    """Return (county, parcel_id, gis_attrs, method)."""
    lat, lon = num(row.get("lat")), num(row.get("lon"))
    if lat and lon:
        for county, url, f in (("lexington", LEX, LEX_F), ("greenville", GVL, GVL_F)):
            a = at_point(url, lat, lon, f)
            if a: return county, a.get("TMS") or a.get("PIN"), a, "lat/lon"
    apn = str(row.get("apn") or "").strip()
    if apn:
        d = re.sub(r"[^0-9A-Za-z]", "", apn).upper()
        if re.fullmatch(r"\d{11}", d):
            pid = f"{d[:6]}-{d[6:8]}-{d[8:]}"
            a = by_id(LEX, "TMS", pid, LEX_F)
            if a: return "lexington", pid, a, "parcel number"
        a = by_id(GVL, "PIN", d, GVL_F)
        if a: return "greenville", d, a, "parcel number"
    addr = ", ".join(str(row.get(k) or "") for k in ("address", "city", "state", "zip") if row.get(k))
    if addr and len(addr) > 8:
        g = geocode(addr if "SC" in addr.upper() else addr + ", SC")
        if g:
            number = (re.match(r"\s*(\d+)", str(row.get("address") or "")) or [None, None])[1]
            for county, url, f in (("lexington", LEX, LEX_F), ("greenville", GVL, GVL_F)):
                a = at_point(url, g[0], g[1], f)
                if a and (not number or str(a.get("PropAddr_Num") or a.get("STRNUM") or number).strip() == number):
                    return county, a.get("TMS") or a.get("PIN"), a, "geocoded address"
                a = near_point(url, g[0], g[1], f, number)
                if a: return county, a.get("TMS") or a.get("PIN"), a, "geocoded address (nearby, number match)"
            return (str(row.get("county") or "").lower() or "unknown"), None, {"lat": g[0], "lon": g[1]}, "geocoded, no parcel service"
    return (str(row.get("county") or "").lower() or "unknown"), None, None, "unmatched"


def main(paths):
    out, con = [], state.connect()
    for path in paths:
        head, rows = read_rows(path)
        cmap = map_columns(head)
        missing = [k for k in ("address", "acres", "price") if k not in cmap]
        print(f"{path}: {len(rows)} rows; mapped {len(cmap)} fields" + (f"; missing {missing}" if missing else ""))
        src = Path(path).stem
        for raw in rows:
            row = {k: raw.get(v) for k, v in cmap.items()}
            acres = num(row.get("acres")) or ((num(row.get("land_sf")) or 0) / 43560 or None)
            price = num(row.get("price"))
            ppa = num(row.get("price_per_acre")) or (price / acres if price and acres else None)
            county, pid, gis, method = match(row)
            gis_acres = (gis or {}).get("Acres") or (gis or {}).get("TACRES")
            rec = dict(source=src, address=row.get("address"), city=row.get("city"), county=county, parcel_id=pid,
                       match=method, listed_acres=acres, gis_acres=gis_acres, price=price,
                       price_per_acre=round(ppa) if ppa else None, listed_zoning=row.get("zoning"),
                       gis_zoning=(gis or {}).get("Zoning"), status=row.get("status"), updated=row.get("updated"),
                       broker=row.get("broker"), contact=row.get("contact"), url=row.get("url"),
                       size_ok=bool(acres and 2.5 <= acres <= 8), price_ok=(ppa is None or ppa <= 500000))
            flags = []
            if gis_acres and acres and abs(gis_acres - acres) / acres > 0.05: flags.append("acreage differs from county")
            if rec["listed_zoning"] and rec["gis_zoning"] and norm(rec["listed_zoning"]) != norm(rec["gis_zoning"]):
                flags.append("zoning differs from parcel record (check zoning map)")
            rec["flags"] = "; ".join(flags)
            out.append(rec)
            if pid:
                sid = f"{county}:{pid}"
                con.execute("INSERT OR IGNORE INTO site VALUES (?,?,?,?,?,?,?)",
                            (sid, "", county, pid, rec["address"] or "", TODAY, TODAY))
                con.execute("UPDATE site SET last_seen=? WHERE site_id=?", (TODAY, sid))
                for field, val in (("status", rec["status"] or "listed"), ("asking_price", price),
                                   ("acres_listed", acres), ("zoning", rec["listed_zoning"]), ("broker", rec["broker"])):
                    if val not in (None, ""):
                        state.observe(con, sid, field, val, f"{src} listing export", str(rec["updated"] or TODAY), "broker_claim", TODAY)
    con.commit()
    Path("data").mkdir(exist_ok=True)
    if out:
        with open("data/listings_matched.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    keep = [r for r in out if r["size_ok"] and r["price_ok"]]
    print(f"{len(out)} listings; {sum(1 for r in out if r['parcel_id'])} matched to parcels; {len(keep)} pass size and price")
    for r in keep:
        print(f"  {r['address']} | {r['county']} {r['parcel_id'] or '-'} | {r['listed_acres']} ac | "
              f"{'$' + format(int(r['price']), ',') if r['price'] else 'unpriced'} | {r['flags']}")


if __name__ == "__main__":
    main(sys.argv[1:] or sorted(str(p) for p in Path("inbox").glob("*") if p.suffix.lower() in (".xlsx", ".csv")))
