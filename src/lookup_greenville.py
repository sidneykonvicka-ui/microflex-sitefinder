"""Look up Greenville County parcels by street (and optional number) and attach zoning, flood,
sewer district, future land use and footprint area. Usage:
  python lookup_greenville.py "PHILLIPS" [STRNUM] ...   (pairs of street, number)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from arcgis import geom, query  # noqa: E402

B = "https://www.gcgis.org/arcgis3/rest/services/GCGIA/GCGIA_FeatureAccess/FeatureServer"
F = "PIN,OWNAM1,OWNAM2,STREET,CITY,STATE,STRNUM,LOCATE,TACRES,LANDUSE,SLPRICE,DEEDDATE,FAIRMKTVAL,POWNNM"


def env(g, pad=0.0):
    return json.dumps({"xmin": g.bounds[0] - pad, "ymin": g.bounds[1] - pad, "xmax": g.bounds[2] + pad,
                       "ymax": g.bounds[3] + pad, "spatialReference": {"wkid": 4326}})


def enrich(p):
    g = geom(p)
    a = dict(p["properties"])
    pt = g.representative_point()
    ptj = json.dumps({"x": pt.x, "y": pt.y, "spatialReference": {"wkid": 4326}})
    z = query(f"{B}/13", geometry=env(g), geometry_type="esriGeometryEnvelope", out_fields="ZONING,JCODE")
    a["ZONING"] = sorted({f"{f['properties']['ZONING']}({round(g.intersection(geom(f)).area / g.area * 100)}%)"
                          for f in z if geom(f) and g.intersection(geom(f)).area / g.area > 0.02})
    fz = query(f"{B}/41", geometry=env(g), geometry_type="esriGeometryEnvelope", out_fields="FLD_ZONE,SFHA_TF")
    a["SFHA_SHARE"] = round(sum(g.intersection(geom(f)).area for f in fz
                                if f["properties"].get("SFHA_TF") == "T" and geom(f)) / g.area, 3)
    sew = query(f"{B}/17", geometry=ptj, geometry_type="esriGeometryPoint", out_fields="SEWERDIST",
                return_geometry=False)
    a["SEWER_DISTRICT"] = sew[0]["properties"]["SEWERDIST"] if sew else ""
    flu = query(f"{B}/21", geometry=ptj, geometry_type="esriGeometryPoint", out_fields="FLU", return_geometry=False)
    a["FUTURE_LAND_USE"] = flu[0]["properties"]["FLU"] if flu else ""
    fps = query(f"{B}/7", geometry=env(g), geometry_type="esriGeometryEnvelope", out_fields="OBJECTID")
    a["BUILT_SF"] = round(sum(g.intersection(geom(f)).area for f in fps if geom(f)) * 364000 * 299000)
    # relief from 2020 contours: min/max elevation of contour lines crossing the parcel
    c = query(f"{B}/4", geometry=env(g), geometry_type="esriGeometryEnvelope", out_fields="*")
    elev = []
    for f in c:
        if geom(f) and geom(f).intersects(g):
            for k, v in f["properties"].items():
                if k.upper() in ("ELEVATION", "ELEV", "CONTOUR", "Z") and isinstance(v, (int, float)):
                    elev.append(v)
    a["RELIEF_FT"] = (max(elev) - min(elev)) if elev else None
    a["LAT"], a["LON"] = round(pt.y, 6), round(pt.x, 6)
    a["MAP"] = f"https://www.google.com/maps/search/?api=1&query={pt.y:.6f},{pt.x:.6f}"
    a["COUNTY_VIEWER"] = "https://www.gcgis.org/apps/greenvillejs/"
    return a


if __name__ == "__main__":
    args = sys.argv[1:]
    for i in range(0, len(args), 2):
        street, num = args[i], args[i + 1] if i + 1 < len(args) else ""
        where = f"LOCATE LIKE '%{street.upper()}%'" + (f" AND STRNUM='{num}'" if num and num != "*" else "")
        where += " AND TACRES>=1"
        for p in query(f"{B}/10", where=where, out_fields=F, max_records=15):
            print(json.dumps(enrich(p)))
