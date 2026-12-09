"""Render an aerial snapshot (Esri World Imagery) with the parcel outline drawn on top.
Usage: python aerial.py lexington|greenville ID out.png"""
import io
import sys
from pathlib import Path

import requests
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
from arcgis import geom, query  # noqa: E402

LEX = "https://maps.lex-co.com/agstserver/rest/services/Property/MapServer/4"
GVL = "https://www.gcgis.org/arcgis3/rest/services/GCGIA/GCGIA_FeatureAccess/FeatureServer/10"
IMG = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/export"


def snapshot(county, pid, out, size=900, pad=0.9):
    layer, fld = (LEX, "TMS") if county == "lexington" else (GVL, "PIN")
    g = geom(query(layer, where=f"{fld}='{pid}'", out_fields=fld)[0])
    x0, y0, x1, y1 = g.bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    half = max(x1 - x0, (y1 - y0) * 1.2) * (0.5 + pad)
    bbox = (cx - half, cy - half / 1.2, cx + half, cy + half / 1.2)
    w, h = size, int(size / 1.2)
    r = requests.get(IMG, params={"bbox": ",".join(map(str, bbox)), "bboxSR": 4326, "imageSR": 4326,
                                  "size": f"{w},{h}", "format": "jpg", "f": "image"}, timeout=90)
    r.raise_for_status()
    im = Image.open(io.BytesIO(r.content)).convert("RGB")
    d = ImageDraw.Draw(im)
    polys = list(g.geoms) if g.geom_type == "MultiPolygon" else [g]
    for p in polys:
        pts = [((x - bbox[0]) / (bbox[2] - bbox[0]) * w, (bbox[3] - y) / (bbox[3] - bbox[1]) * h)
               for x, y in p.exterior.coords]
        d.line(pts + [pts[0]], fill=(255, 230, 0), width=4)
    im.save(out, quality=85)
    return out


if __name__ == "__main__":
    print(snapshot(sys.argv[1], sys.argv[2], sys.argv[3]))
