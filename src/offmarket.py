"""Off-market screen: GIS candidates not listed in any CoStar export, run through the same checks as listings.

Usage: python src/offmarket.py [n_lex] [n_gvl]   -> data/offmarket/analysis.csv
Owner, mailing address, last sale and assessed value come from the county parcel record (public).
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from analyze_costar import LEX, GVL, screen_parcels  # noqa: E402
from arcgis import query  # noqa: E402

OUT = Path("data/offmarket"); OUT.mkdir(parents=True, exist_ok=True)
# found listed or recently transferred during the pilot
KNOWN_LISTED = {"005424-01-008", "005498-05-002", "007600-02-017", "005200-01-001", "0547030100149", "0530030100200",
                "0530070100900"}


def costar_parcels():
    ids = set()
    for p in ["data/costar/analysis.csv", "data/costar/b/analysis.csv"]:
        if Path(p).exists():
            for s in pd.read_csv(p).parcel_ids.dropna(): ids.update(x.strip() for x in str(s).split(";"))
    return ids


def ms_date(v):
    try:
        return datetime.utcfromtimestamp(float(v) / 1000).date().isoformat() if pd.notna(v) and float(v) > 0 else ""
    except (TypeError, ValueError):
        return ""


def rows():
    n_lex = int(sys.argv[1]) if len(sys.argv) > 1 else 90
    n_gvl = int(sys.argv[2]) if len(sys.argv) > 2 else 130
    skip = costar_parcels() | KNOWN_LISTED
    l = pd.read_csv("data/lexington/ranked.csv"); g = pd.read_csv("data/greenville/ranked.csv")
    l = l[~l.TMS.isin(skip)].nlargest(n_lex, "SCORE"); g = g[~g.PIN.isin(skip)].nlargest(n_gvl, "SCORE")
    out = []
    for r in l.itertuples():
        out.append(dict(county="Lexington", pid=r.TMS, address=" ".join(str(x) for x in (r.PropAddr_Num, r.PropAddr_Str, r.PropAddr_Suf)
                                                                              if pd.notna(x) and str(x) not in ("0", "nan")).title(),
                        city=str(r.PropAddr_City).title() if pd.notna(r.PropAddr_City) else "Lexington area",
                        owner=r.Owner, mail=", ".join(str(x) for x in (r.MailAddr, r.MailAddr_City, r.MailAddr_State) if pd.notna(x)),
                        last_sale_price=r.SalePrice, last_sale_date=ms_date(r.SaleDate), assessed=r.MktTotal,
                        lat=r.LAT, lon=r.LON, gis_score=r.SCORE, node=r.NEAREST_NODE, node_mi=r.MILES_TO_NODE))
    for r in g.itertuples():
        out.append(dict(county="Greenville", pid=r.PIN, address=" ".join(str(x) for x in (r.STRNUM, r.LOCATE) if pd.notna(x) and str(x) not in ("0", "nan")).title(),
                        city=str(r.ZJURIS).replace("City of ", "").replace("Greenville County (unincorp.)", "Greenville County"),
                        owner=" ".join(str(x) for x in (r.OWNAM1, r.OWNAM2) if pd.notna(x)),
                        mail=", ".join(str(x) for x in (r.STREET, r.CITY, r.STATE) if pd.notna(x)),
                        last_sale_price=r.SLPRICE, last_sale_date=ms_date(r.DEEDDATE), assessed=r.FAIRMKTVAL,
                        lat=r.LAT, lon=r.LON, gis_score=r.SCORE, node=r.NEAREST_NODE, node_mi=r.MILES_TO_NODE))
    return out


def work(r):
    url, key = (f"{LEX}/Property/MapServer/4", "TMS") if r["county"] == "Lexington" else (f"{GVL}/10", "PIN")
    try:
        feats = query(url, where=f"{key}='{r['pid']}'", out_fields="*")
        r.update(screen_parcels(r["county"], feats))
    except Exception as e:  # noqa: BLE001
        r["match_error"] = f"GIS error: {e}"[:120]
    # columns the listing tools expect
    r.update(parcel_ids=r["pid"], listing_acres=r.get("gis_acres"), costar_acres=None, price=None, price_per_acre=None,
             status="Y", listed_zoning="", acreage_note="", secondary_type="Commercial", days_on_market=None,
             submarket=r["node"], costar_id=int(abs(hash(r["pid"])) % 10**8),
             map=f"https://www.google.com/maps/search/?api=1&query={r['lat']:.6f},{r['lon']:.6f}")
    try:
        held = (date.today() - date.fromisoformat(r["last_sale_date"])).days / 365.25 if r["last_sale_date"] else None
    except ValueError:
        held = None
    r["years_held"] = round(held, 1) if held else None
    return r


if __name__ == "__main__":
    rs = rows(); print("screening", len(rs), flush=True)
    with ThreadPoolExecutor(6) as ex:
        rs = list(ex.map(work, rs))
    pd.DataFrame(rs).to_csv(OUT / "analysis.csv", index=False)
    print("wrote", OUT / "analysis.csv")
