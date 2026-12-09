"""Off-market screen for Lexington County, SC (Columbia MSA west side) using the county's
public ArcGIS server (maps.lex-co.com/agstserver).

Filters: 2.5–8 acre parcels that are either coded GENERAL COMMERCIAL - UNIMPROVED, or are
unimproved and zoned ID / GC / C2 / C3 / LM / LC. Blank zoning means the parcel is inside a
municipality whose zoning the county layer does not carry: confirm with the town.
Tags: mapped building footprint area, sewer and water lines within ~250 ft (provider named).
"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from arcgis import geom, query  # noqa: E402

L = "https://maps.lex-co.com/agstserver/rest/services"
OUT = Path(__file__).resolve().parents[1] / "data" / "lexington"
OUT.mkdir(parents=True, exist_ok=True)
FT_DEG = 1 / 364000  # ~1 ft in degrees latitude at 34N (rough; fine for a screen)

FIELDS = ("TMS,Owner,MailAddr,MailAddr_City,MailAddr_State,PropAddr_Num,PropAddr_Str,PropAddr_Suf,"
          "PropAddr_City,PropTypeDesc,Acres,Zoning,ImpNum,MktTotal,SaleDate,SalePrice,Lat_Cntrd,Long_Cntrd")


def near(layer, g, feet):
    b = g.buffer(feet * FT_DEG)
    env = json.dumps({"xmin": b.bounds[0], "ymin": b.bounds[1], "xmax": b.bounds[2], "ymax": b.bounds[3],
                      "spatialReference": {"wkid": 4326}})
    hits = [f for f in query(layer, geometry=env, geometry_type="esriGeometryEnvelope", out_fields="Provider")
            if geom(f) is not None and geom(f).intersects(b)]
    return sorted({(f["properties"].get("Provider") or "?") for f in hits})


def main():
    where = ("Acres>=2.5 AND Acres<=8 AND (PropTypeDesc='GENERAL COMMERCIAL - UNIMPROVED' OR "
             "(PropTypeDesc LIKE '%UNIMPROVED%' AND Zoning IN ('ID','GC','C2','C3','LM','LC')))")
    parcels = query(f"{L}/Property/MapServer/4", where=where, out_fields=FIELDS)
    print("parcels", len(parcels), file=sys.stderr)
    rows, feats = [], []
    for i, p in enumerate(parcels):
        g = geom(p)
        if g is None:
            continue
        env = json.dumps({"xmin": g.bounds[0], "ymin": g.bounds[1], "xmax": g.bounds[2], "ymax": g.bounds[3],
                          "spatialReference": {"wkid": 4326}})
        fps = query(f"{L}/BuildingFootprints/MapServer/0", geometry=env, geometry_type="esriGeometryEnvelope",
                    out_fields="OBJECTID")
        built_sf = sum(g.intersection(geom(f)).area for f in fps if geom(f)) * (364000 * 302000)
        if built_sf > 1500:
            continue
        a = p["properties"]
        pt = g.representative_point()
        a.update(
            BUILT_SF=round(built_sf),
            SEWER_WITHIN_250FT="; ".join(near(f"{L}/WaterSewer/MapServer/0", g, 250)),
            WATER_WITHIN_250FT="; ".join(near(f"{L}/WaterSewer/MapServer/1", g, 250)),
            LAT=round(pt.y, 6), LON=round(pt.x, 6),
            MAP=f"https://www.google.com/maps/search/?api=1&query={pt.y:.6f},{pt.x:.6f}",
        )
        rows.append(a)
        feats.append({"type": "Feature", "geometry": p["geometry"], "properties": a})
        if i % 25 == 0:
            print(i, len(rows), file=sys.stderr)
    with open(OUT / "candidates.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    (OUT / "candidates.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    print("written", len(rows), file=sys.stderr)


if __name__ == "__main__":
    main()
