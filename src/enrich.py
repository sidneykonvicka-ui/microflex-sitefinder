"""Constraint enrichment for a short list of parcels (finalists), any county.
Adds: FEMA SFHA share, NWI wetland share, terrain relief from county contours.
Usage: python enrich.py lexington TMS1 TMS2 ...   |   python enrich.py greenville PIN1 PIN2 ...
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from arcgis import geom, query  # noqa: E402

LEX = "https://maps.lex-co.com/agstserver/rest/services"
GVL = "https://www.gcgis.org/arcgis3/rest/services/GCGIA/GCGIA_FeatureAccess/FeatureServer"
NWI = "https://fwspublicservices.wim.usgs.gov/wetlandsmapservice/rest/services/Wetlands/MapServer/0"
SQFT_PER_DEG2 = 364000 * 302000


def env(g):
    return json.dumps({"xmin": g.bounds[0], "ymin": g.bounds[1], "xmax": g.bounds[2], "ymax": g.bounds[3],
                       "spatialReference": {"wkid": 4326}})


def share(g, feats, pred=lambda p: True):
    return round(sum(g.intersection(geom(f)).area for f in feats if geom(f) and pred(f["properties"])) / g.area, 3)


def relief(g, layer, field_candidates=("ELEVATION", "Elevation", "CONTOUR", "Contour", "ELEV", "Elev", "Contour_Elev", "CONTOUR_FT", "Elev_ft", "ELEVATION_FT")):
    vals = []
    for f in query(layer, geometry=env(g), geometry_type="esriGeometryEnvelope", out_fields="*"):
        if geom(f) and geom(f).intersects(g):
            for k in field_candidates:
                v = f["properties"].get(k)
                if isinstance(v, (int, float)):
                    vals.append(v)
                    break
    return (max(vals) - min(vals)) if vals else None


def run(county, ids):
    out = []
    for pid in ids:
        if county == "lexington":
            p = query(f"{LEX}/Property/MapServer/4", where=f"TMS='{pid}'", out_fields="*")[0]
            g = geom(p)
            fz = query(f"{LEX}/EnvironRec/MapServer/17", geometry=env(g), geometry_type="esriGeometryEnvelope")
            sfha = share(g, fz, lambda a: str(a.get("FLD_ZONE") or a.get("ZONE") or a.get("Zone") or "")
                         .upper().startswith(("A", "V")))
            rel = relief(g, f"{LEX}/Contours_2ft_2010/MapServer/0")
        else:
            p = query(f"{GVL}/10", where=f"PIN='{pid}'", out_fields="*")[0]
            g = geom(p)
            fz = query(f"{GVL}/41", geometry=env(g), geometry_type="esriGeometryEnvelope")
            sfha = share(g, fz, lambda a: a.get("SFHA_TF") == "T")
            rel = relief(g, f"{GVL}/4")
        wet = query(NWI, geometry=env(g), geometry_type="esriGeometryEnvelope", out_fields="WETLAND_TYPE,ATTRIBUTE")
        a = {
            "ID": pid,
            "GIS_ACRES": round(g.area * SQFT_PER_DEG2 / 43560, 2),
            "SFHA_SHARE": sfha,
            "NWI_WETLAND_SHARE": share(g, wet),
            "NWI_TYPES": sorted({f["properties"].get("WETLAND_TYPE") for f in wet
                                 if geom(f) and geom(f).intersects(g)} - {None}),
            "RELIEF_FT": rel,
            "SHAPE_COMPACTNESS": round(4 * 3.14159 * g.area / (g.length ** 2), 2),  # 1 = circle, <0.4 = odd shape
        }
        a["EST_USABLE_ACRES"] = round(a["GIS_ACRES"] * (1 - min(1, a["SFHA_SHARE"] + a["NWI_WETLAND_SHARE"])), 2)
        out.append(a)
        print(json.dumps(a), flush=True)
    return out


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2:])
