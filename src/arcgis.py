"""Minimal ArcGIS REST helpers: paged queries returning GeoJSON-like dicts."""
import json
import time

import requests
from shapely.geometry import shape

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "site-screen/0.1 (research)"


def query(layer_url, where="1=1", out_fields="*", geometry=None, geometry_type=None,
          spatial_rel="esriSpatialRelIntersects", return_geometry=True, out_sr=4326,
          page_size=1000, max_records=None, in_sr=4326):
    """Page through a FeatureServer/MapServer layer and return a list of GeoJSON features."""
    feats, offset = [], 0
    while True:
        params = {
            "where": where, "outFields": out_fields, "returnGeometry": str(return_geometry).lower(),
            "outSR": out_sr, "f": "geojson", "resultOffset": offset, "resultRecordCount": page_size,
        }
        if geometry is not None:
            params.update(geometry=geometry if isinstance(geometry, str) else json.dumps(geometry),
                          geometryType=geometry_type, spatialRel=spatial_rel, inSR=in_sr)
        for attempt in range(4):
            try:
                r = requests.post(f"{layer_url}/query", data=params, timeout=(15, 60),
                                  headers=SESSION.headers)
                r.raise_for_status()
                data = r.json()
                break
            except Exception:  # noqa: BLE001 - retry transient GIS errors
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)
        if "error" in data:
            raise RuntimeError(data["error"])
        batch = data.get("features", [])
        feats.extend(batch)
        if max_records and len(feats) >= max_records:
            return feats[:max_records]
        exceeded = data.get("exceededTransferLimit") or data.get("properties", {}).get("exceededTransferLimit")
        if not batch or (len(batch) < page_size and not exceeded):
            return feats
        offset += len(batch)


def geom(feature):
    g = feature.get("geometry")
    return shape(g) if g else None
