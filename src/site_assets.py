"""Aerial (parcel outline) and street-map locator images for a list of sites.

Usage: python src/site_assets.py data/costar/b/final.csv docs/andy/img
Each row needs county, parcel_ids (';'-separated, optional), lat, lon, costar_id.
"""
import io, json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests
from PIL import Image, ImageDraw
from shapely.geometry import Point, shape
from shapely.ops import unary_union

LEX = "https://maps.lex-co.com/agstserver/rest/services/Property/MapServer/4"
GVL = "https://www.gcgis.org/arcgis3/rest/services/GCGIA/GCGIA_FeatureAccess/FeatureServer/10"
IMG = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/export"
STREET = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/export"


def parcel_geom(county, ids):
    url, key = (LEX, "TMS") if county == "Lexington" else (GVL, "PIN")
    where = f"{key} IN ({','.join(repr(i.strip()) for i in ids)})"
    fs = requests.post(url + "/query", data=dict(where=where, outFields=key, outSR=4326, f="geojson"), timeout=60).json()["features"]
    return unary_union([shape(f["geometry"]) for f in fs]) if fs else None


def export(url, bbox, w, h):
    r = requests.get(url, params={"bbox": ",".join(map(str, bbox)), "bboxSR": 4326, "imageSR": 4326, "size": f"{w},{h}",
                                  "format": "jpg", "f": "image"}, timeout=90)
    r.raise_for_status()
    return Image.open(io.BytesIO(r.content)).convert("RGB")


def to_px(bbox, w, h):
    return lambda x, y: ((x - bbox[0]) / (bbox[2] - bbox[0]) * w, (bbox[3] - y) / (bbox[3] - bbox[1]) * h)


def make(row, out):
    cid = int(row["costar_id"]); a, m = out / f"{cid}_aerial.jpg", out / f"{cid}_map.jpg"
    ids = [i for i in str(row.get("parcel_ids") or "").split(";") if i.strip() and i.strip() != "nan"]
    g = parcel_geom(row["county"], ids) if ids and row["county"] in ("Lexington", "Greenville") else None
    lat, lon = float(row["lat"]), float(row["lon"])
    W, H = 1200, 860
    if g is not None:
        x0, y0, x1, y1 = g.bounds; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        half = max(x1 - x0, (y1 - y0) * W / H) * 0.95
    else:
        cx, cy, half = lon, lat, 0.0035
    bbox = (cx - half, cy - half * H / W, cx + half, cy + half * H / W)
    im = export(IMG, bbox, W, H); d = ImageDraw.Draw(im); px = to_px(bbox, W, H)
    if g is not None:
        for p in (g.geoms if g.geom_type == "MultiPolygon" else [g]):
            pts = [px(x, y) for x, y in p.exterior.coords]; d.line(pts + [pts[0]], fill=(255, 214, 0), width=5)
    else:
        x, y = px(lon, lat); d.ellipse([x - 14, y - 14, x + 14, y + 14], outline=(255, 214, 0), width=5)
    im.save(a, quality=82)
    # locator: ~2.5 miles across
    hw = 0.022; bb = (lon - hw, lat - hw * 0.7, lon + hw, lat + hw * 0.7)
    sm = export(STREET, bb, 900, 630); d = ImageDraw.Draw(sm); x, y = to_px(bb, 900, 630)(lon, lat)
    d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=(193, 18, 31), outline="white", width=4)
    sm.save(m, quality=82)
    return cid


def main(csv, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    rows = pd.read_csv(csv).to_dict("records")
    with ThreadPoolExecutor(6) as ex:
        for r in ex.map(lambda r: _safe(r, out), rows): print(r)


def _safe(r, out):
    try: return make(r, out)
    except Exception as e:  # noqa: BLE001
        return f"ERR {r.get('address')}: {e}"


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
