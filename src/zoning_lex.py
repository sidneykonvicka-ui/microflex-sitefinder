"""Lexington County jurisdiction + street-class check for finalist parcels.
For each TMS: municipality, county zoning district, overlays, and the class of every road within 75 ft."""
import json, sys, requests
B = "https://maps.lex-co.com/agstserver/rest/services"
TMS = sys.argv[1:] or ["005424-01-008","005498-05-002","005498-05-003","005596-02-037","004498-03-067","003500-04-040","007600-02-017","005200-01-001"]
def q(path, **p):
    p.setdefault("f","json"); p.setdefault("outFields","*")
    for _ in range(3):
        try: return requests.post(f"{B}/{path}/query", data=p, timeout=(15,60)).json()
        except Exception as e: err = e
    raise err
def poly(tms):
    r = q("Property/MapServer/4", where=f"TMS='{tms}'", returnGeometry="true", outSR=4326)
    return r["features"][0] if r.get("features") else None
def hit(path, g, fields, dist=None):
    p = dict(geometry=json.dumps(g), geometryType="esriGeometryPolygon", inSR=4326, spatialRel="esriSpatialRelIntersects", returnGeometry="false", outFields=fields)
    if dist: p.update(distance=dist, units="esriSRUnit_Foot")
    return [f["attributes"] for f in q(path, **p).get("features", [])]
out = {}
for t in TMS:
    f = poly(t)
    if not f: print(t, "not found"); continue
    g = dict(f["geometry"], spatialReference={"wkid":4326})
    a = f["attributes"]
    rec = dict(zoning_field=a.get("Zoning"),
        municipality=[m["NAME"] for m in hit("Municipalities/MapServer/1", g, "NAME")] or ["unincorporated"],
        county_zoning=sorted({z.get("NameAbbr") or z.get("Name") for z in hit("PlanZoning/MapServer/6", g, "Name,NameAbbr")}),
        overlays={n: sorted({str(x.get("Name") or x.get("NAME") or "yes") for x in hit(f"PlanZoning/MapServer/{i}", g, "*")})
                  for i, n in [(0,"scenic_corridor"),(3,"transitional_buffer"),(5,"neighborhood_appearance"),(18,"central_district")]},
        roads=sorted({f'{r["ProperName"]}: {r["RoadClass_LexCo"]}' for r in hit("Roads/MapServer/0", g, "ProperName,RoadClass_LexCo", 75)}))
    rec["overlays"] = {k: v for k, v in rec["overlays"].items() if v}
    out[t] = rec; print(t, json.dumps(rec))
json.dump(out, open("data/lexington/zoning_check.json","w"), indent=1)
