"""For each Lexington parcel: zoning districts within 150 ft (ring outside the parcel), and length of the parcel
boundary facing Restrictive districts (R1,R2,R3,D,RA,RD), which trigger the large 'R' buffers in Sec. 23.60."""
import json, sys, requests
from shapely.geometry import shape
from shapely.ops import unary_union
B = "https://maps.lex-co.com/agstserver/rest/services"
FT = 1/364000
RESTRICTIVE = {"R1","R2","R3","D","RA","RD"}
def gj(path, **p):
    p.update(f="geojson", outSR=4326, outFields=p.get("outFields","*"))
    return requests.post(f"{B}/{path}/query", data=p, timeout=(15,90)).json().get("features", [])
out = {}
for t in sys.argv[1:]:
    P = shape(gj("Property/MapServer/4", where=f"TMS='{t}'")[0]["geometry"])
    ring = P.buffer(150*FT).difference(P)
    b = ring.bounds
    env = dict(geometry=f"{b[0]},{b[1]},{b[2]},{b[3]}", geometryType="esriGeometryEnvelope", inSR=4326, spatialRel="esriSpatialRelIntersects")
    z = {}
    restrictive = []
    for f in gj("PlanZoning/MapServer/6", **env):
        g = shape(f["geometry"]); k = f["properties"]["NameAbbr"]
        a = ring.intersection(g).area / ring.area
        if a > 0.005: z[k] = round(z.get(k, 0) + a, 2)
        if k in RESTRICTIVE: restrictive.append(g)
    edge_r = 0
    if restrictive:
        R = unary_union(restrictive)
        edge_r = P.boundary.intersection(R.buffer(150*FT)).length / FT
    nb = gj("Property/MapServer/4", **env, outFields="TMS,PropTypeDesc,ImpNum")
    res_neighbors = sorted({n["properties"]["TMS"] for n in nb if n["properties"]["TMS"] != t
                            and "RESIDENTIAL - IMPROVED" in (n["properties"]["PropTypeDesc"] or "")
                            and shape(n["geometry"]).distance(P) < 150*FT})
    out[t] = dict(ring_zoning=z, boundary_ft_within_150ft_of_restrictive=round(edge_r), perimeter_ft=round(P.boundary.length/FT),
                  improved_residential_neighbors_150ft=res_neighbors)
    print(t, json.dumps(out[t]))
json.dump(out, open("data/lexington/neighbors.json", "w"), indent=1)
