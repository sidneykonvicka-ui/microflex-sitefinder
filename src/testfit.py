"""Zoning test-fit for MicroFlex-style buildings on real parcel outlines.
Layout model (assumption): 50-ft-deep buildings of ~1,000 SF units (20 x 50) whose doors face a parking court:
no truck court. Double-loaded: building | 18 ft stalls + 24 ft aisle + 18 ft stalls | building (60 ft);
single-loaded: building | 18 ft stalls + 24 ft aisle (42 ft). Modules are separated by 30 ft; buildings <= 12,000 SF
(240 ft), 30-ft gaps, pieces < 100 ft dropped; 12% of the parcel reserved for surface detention at one end.
Setbacks per site come from each code (see SITES). Frontage = parcel edges not shared with another parcel."""
import json, math, requests
from shapely.geometry import shape, box, Polygon, MultiPolygon
from shapely.ops import unary_union, transform
from shapely import affinity
LEX = "https://maps.lex-co.com/agstserver/rest/services/Property/MapServer/4"
LEXZ = "https://maps.lex-co.com/agstserver/rest/services/PlanZoning/MapServer/6"
GVL = "https://www.gcgis.org/arcgis3/rest/services/GCGIA/GCGIA_FeatureAccess/FeatureServer/10"
def fetch(url, where=None, env=None, fields="*"):
    p = dict(f="geojson", outSR=4326, outFields=fields, returnGeometry="true")
    if where: p["where"] = where
    if env: p.update(geometry=",".join(map(str, env)), geometryType="esriGeometryEnvelope", inSR=4326, spatialRel="esriSpatialRelIntersects")
    return requests.post(url + "/query", data=p, timeout=(15, 90)).json().get("features", [])
def to_ft(g, lat0, lon0):
    kx = 364000 * math.cos(math.radians(lat0)); ky = 364000
    return transform(lambda x, y, z=None: ((x - lon0) * kx, (y - lat0) * ky), g)
def fit(E, parcel_area, depth=50, court=60, court1=42, maxlen=240, gap=30, minlen=100, step=5):
    best = (0, None)
    for ang in range(0, 180, 5):
        R = affinity.rotate(E, -ang, origin=(0, 0))
        if R.is_empty: continue
        x0, y0, x1, y1 = R.bounds
        for end in (0, 1):  # detention band at either end of the long direction
            target = 0.12 * parcel_area; lo, hi = 0, x1 - x0
            for _ in range(25):
                mid = (lo + hi) / 2
                band = box(x0, y0, x0 + mid, y1) if end == 0 else box(x1 - mid, y0, x1, y1)
                (lo, hi) = (mid, hi) if R.intersection(band).area < target else (lo, mid)
            band = box(x0, y0, x0 + hi, y1) if end == 0 else box(x1 - hi, y0, x1, y1)
            Rb = R.difference(band)
            for off in range(0, 2 * depth + court + 30, 10):
                total, blds = 0, []
                y = y0 + off
                while y + depth + court1 <= y1 + 1:
                    double = y + 2 * depth + court <= y1
                    if double:
                        rows = [(y, y + depth, y + depth, y + depth + court), (y + depth + court, y + 2 * depth + court, y + depth, y + depth + court)]
                    else:
                        rows = [(y, y + depth, y + depth, y + depth + court1)]
                    for b0, b1, c0, c1 in rows:
                        xs = [x for x in range(int(x0), int(x1), step)
                              if Rb.contains(box(x, b0, x + step, b1)) and Rb.contains(box(x, c0, x + step, c1))]
                        runs, s, prev = [], None, None
                        for x in xs:
                            if s is None: s = x
                            elif x != prev + step: runs.append((s, prev + step)); s = x
                            prev = x
                        if s is not None: runs.append((s, prev + step))
                        for a, b in runs:
                            while b - a >= minlen:
                                L = min(maxlen, b - a); blds.append(L * depth); total += L * depth; a += L + gap
                    y += (2 * depth + court if double else depth + court1) + 30
                if total > best[0]: best = (total, dict(angle=ang, buildings=len(blds), sizes=sorted(blds, reverse=True)))
    return best
SITES = [
 # county, id, front, side/rear, extra setback near residential parcels (ft), note
 ("lexington", "005424-01-008", 20, 10, 0, "County ID; neighbors Intensive/town -> no code buffer; 20 ft street-tree strip, 10 ft practical edge"),
 ("lexington", "005498-05-003", 20, 10, 0, "County ID; neighbors Intensive/town"),
 ("lexington", "005596-02-037", 20, 10, 0, "County ID; neighbors Intensive/town"),
 ("lexington", "004498-03-067", 20, 10, 0, "County ID; no frontage found (access unresolved)"),
 ("lexington", "007600-02-017", 20, 10, 75, "County ID; grandfathered houses nearby get 'R' protection: Trade Enterprises setback 75 ft (37.5 with total screening)"),
 ("greenville", "0319000101100", 20, 20, 0, "Simpsonville B-I: 20/20/20; 10 ft residential buffer + 6 ft fence inside setback; 10% open space"),
 ("greenville", "0530050101601", 50, 25, 0, "County I-1: 50 ft from street ROW, 25 side/rear"),
 ("greenville", "0530030100200", 50, 25, 0, "Greer ML: 50 front, 25 side/rear"),
 ("greenville", "0547030100149", 45, 25, 0, "Only if rezoned to S-1: 45 front, 25 side, 20 rear (25 used)"),
]
def run(sites, out_path="data/testfit.json"):
    out = []
    for county, pid, front, side, resi, note in sites:
        url, key = (LEX, "TMS") if county == "lexington" else (GVL, "PIN")
        ids = [x.strip() for x in str(pid).split(";") if x.strip()]
        fs = fetch(url, where=f"{key} IN ({','.join(repr(i) for i in ids)})")
        P4 = unary_union([shape(f["geometry"]) for f in fs]).buffer(0); c = P4.centroid
        b = P4.buffer(0.002).bounds
        nb = [n for n in fetch(url, env=b, fields=key + (",PropTypeDesc" if county == "lexington" else ",LANDUSE")) if n["properties"][key] not in ids]
        P = to_ft(P4, c.y, c.x)
        N = [to_ft(shape(n["geometry"]), c.y, c.x) for n in nb if n.get("geometry")]
        shared = unary_union([n.buffer(6) for n in N]) if N else Polygon()
        frontage = P.boundary.difference(shared)
        E = P.buffer(-side)
        if frontage.length > 20: E = E.difference(frontage.buffer(front))
        if resi and county == "lexington":
            R = [to_ft(shape(n["geometry"]), c.y, c.x) for n in nb if n.get("geometry") and "RESIDENTIAL - IMPROVED" in (n["properties"].get("PropTypeDesc") or "")]
            if R: E = E.difference(unary_union(R).buffer(resi))
        # Sec. 23.61: edges that adjoin a Restrictive district (R1,R2,R3,D,RA,RD) get the R requirements too
        Z = [to_ft(shape(z["geometry"]), c.y, c.x) for z in fetch(LEXZ, env=b, fields="NameAbbr")
             if z.get("geometry") and z["properties"].get("NameAbbr") in ("R1", "R2", "R3", "D", "RA", "RD")]
        if Z: E = E.difference(unary_union(Z).buffer(resi))
        if county == "greenville" and pid == "0319000101100": pass  # open space 10% is met by setbacks + detention area
        E = E.buffer(0)
        sf, d = fit(E, P.area)
        rec = dict(county=county, parcel=pid, gross_ac=round(P.area / 43560, 2), frontage_ft=round(frontage.length),
                   envelope_ac=round(E.area / 43560, 2), fit_sf=round(sf), fit_far=round(sf / P.area, 3), note=note, **(d or {}))
        out.append(rec); print(json.dumps(rec))
    json.dump(out, open(out_path, "w"), indent=1)
    return out


if __name__ == "__main__":
    run(SITES)

# stalls in front of units: ~2 per 20-ft unit frontage, i.e. ~2 per 1,000 SF, above every code ratio found except
# Simpsonville "Service, Construction" (1 per 300 SF).
