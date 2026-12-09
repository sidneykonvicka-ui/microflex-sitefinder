"""Off-market screen for Greenville County, SC using the county's public GCGIA feature service.

Filters: 2.5–8 acre tax parcels whose interior point falls in a zoning district that
allows (or plausibly allows) small-bay flex, with no mapped building footprint.
Then tags flood share, sewer district, and future land use. Output: CSV + GeoJSON.
"""
import csv
import json
import sys
from pathlib import Path

from concurrent.futures import ThreadPoolExecutor

from shapely.geometry import mapping
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).parent))
from arcgis import geom, query  # noqa: E402

B = "https://www.gcgis.org/arcgis3/rest/services/GCGIA/GCGIA_FeatureAccess/FeatureServer"
OUT = Path(__file__).resolve().parents[1] / "data" / "greenville"
OUT.mkdir(parents=True, exist_ok=True)

# JCODE -> jurisdiction label and districts worth screening. Permissions are NOT assumed:
# every district must still be checked against that jurisdiction's use table.
TARGET = {
    "45045": ("Greenville County (unincorp.)", ["I-1", "I-2", "S-1", "C-2", "C-3", "BTD", "IX"]),
    "30985": ("City of Greer", ["ML", "CG"]),
    "45115": ("City of Mauldin", ["C-2", "I-1", "S-1"]),
    "66580": ("City of Simpsonville", ["B-I", "B-G", "ID"]),
    "27070": ("City of Fountain Inn", ["C-2", "I-1", "S-1"]),
    "72430": ("City of Travelers Rest", ["C-2", "I-1", "S-1"]),
}


def main():
    clauses = [f"(JCODE='{j}' AND ZONING IN ({','.join(repr(z) for z in zs)}))" for j, (_, zs) in TARGET.items()]
    zoning = query(f"{B}/13", where=" OR ".join(clauses), out_fields="ZONING,JCODE")
    zgeoms = [geom(f) for f in zoning]
    ztree = STRtree(zgeoms)
    print("zoning polygons", len(zoning), file=sys.stderr)

    parcels = query(f"{B}/10", where="TACRES>=2.5 AND TACRES<=8",
                    out_fields="PIN,OWNAM1,OWNAM2,STREET,CITY,STATE,STRNUM,LOCATE,TACRES,LANDUSE,"
                               "SLPRICE,DEEDDATE,FAIRMKTVAL,JURIS,SUBDIV,POWNNM")
    print("parcels 2.5-8ac", len(parcels), file=sys.stderr)

    cands = []
    for p in parcels:
        g = geom(p)
        if g is None or g.is_empty:
            continue
        pt = g.representative_point()
        hits = [i for i in ztree.query(pt) if zgeoms[i].contains(pt)]
        if not hits:
            continue
        z = zoning[hits[0]]["properties"]
        p["properties"]["ZONING"] = z["ZONING"]
        p["properties"]["ZJURIS"] = TARGET[z["JCODE"]][0]
        cands.append((p, g))
    print("zoned candidates", len(cands), file=sys.stderr)

    # Building footprints: drop parcels with >1,500 SF of mapped footprint (sheds tolerated).
    def footprint(pg):
        p, g = pg
        env = json.dumps({"xmin": g.bounds[0], "ymin": g.bounds[1], "xmax": g.bounds[2], "ymax": g.bounds[3],
                          "spatialReference": {"wkid": 4326}})
        fps = query(f"{B}/7", geometry=env, geometry_type="esriGeometryEnvelope", out_fields="OBJECTID")
        built_sf = sum(g.intersection(geom(f)).area for f in fps if geom(f) is not None) * (364000 * 299000)
        p["properties"]["BUILT_SF"] = round(built_sf)
        return built_sf <= 1500

    def safe(fn):
        def w(x):
            try:
                return fn(x)
            except Exception as e:  # noqa: BLE001 - one bad parcel must not sink the run
                print("skip", x[0]["properties"].get("PIN"), e, file=sys.stderr)
                return None
        return w

    with ThreadPoolExecutor(8) as ex:
        keep = list(ex.map(safe(footprint), cands))
    vacant = [pg for pg, k in zip(cands, keep) if k]
    print("vacant candidates", len(vacant), file=sys.stderr)

    def tag(pg):
        p, g = pg
        env = json.dumps({"xmin": g.bounds[0], "ymin": g.bounds[1], "xmax": g.bounds[2], "ymax": g.bounds[3],
                          "spatialReference": {"wkid": 4326}})
        fz = query(f"{B}/41", geometry=env, geometry_type="esriGeometryEnvelope", out_fields="FLD_ZONE,SFHA_TF")
        sfha = sum(g.intersection(geom(f)).area for f in fz if f["properties"].get("SFHA_TF") == "T" and geom(f))
        pt = g.representative_point()
        ptj = json.dumps({"x": pt.x, "y": pt.y, "spatialReference": {"wkid": 4326}})
        sew = query(f"{B}/17", geometry=ptj, geometry_type="esriGeometryPoint", out_fields="SEWERDIST",
                    return_geometry=False)
        flu = query(f"{B}/21", geometry=ptj, geometry_type="esriGeometryPoint", out_fields="FLU,Place",
                    return_geometry=False)
        a = p["properties"]
        a.update(
            SFHA_SHARE=round(sfha / g.area, 3) if g.area else None,
            SEWER_DISTRICT=sew[0]["properties"]["SEWERDIST"] if sew else "",
            FUTURE_LAND_USE=flu[0]["properties"]["FLU"] if flu else "",
            LAT=round(pt.y, 6), LON=round(pt.x, 6),
            MAP=f"https://www.google.com/maps/search/?api=1&query={pt.y:.6f},{pt.x:.6f}",
        )
        return a, {"type": "Feature", "geometry": mapping(g), "properties": a}

    with ThreadPoolExecutor(8) as ex:
        res = [r for r in ex.map(safe(tag), vacant) if r]
    rows = [r[0] for r in res]
    features = [r[1] for r in res]

    with open(OUT / "candidates.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["PIN"])
        w.writeheader()
        w.writerows(rows)
    (OUT / "candidates.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    print("written", len(rows), file=sys.stderr)


if __name__ == "__main__":
    main()
