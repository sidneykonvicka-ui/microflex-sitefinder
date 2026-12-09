"""Approximate parcel dimensions (feet) from the minimum rotated rectangle, plus Lexington sewer/water proximity."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from arcgis import geom, query
from screen_lexington import near, L
GVL = "https://www.gcgis.org/arcgis3/rest/services/GCGIA/GCGIA_FeatureAccess/FeatureServer/10"
def dims(g):
    r = g.minimum_rotated_rectangle; xs = list(r.exterior.coords)
    import math
    d = [math.hypot((xs[i+1][0]-xs[i][0])*302000, (xs[i+1][1]-xs[i][1])*364000) for i in range(2)]
    return sorted(round(x) for x in d)
for county, pid in [a.split(':') for a in sys.argv[1:]]:
    if county == 'lexington':
        g = geom(query(f"{L}/Property/MapServer/4", where=f"TMS='{pid}'")[0])
        print(pid, dims(g), 'sewer<=250ft:', near(f"{L}/WaterSewer/MapServer/0", g, 250), 'water<=250ft:', near(f"{L}/WaterSewer/MapServer/1", g, 250))
    else:
        g = geom(query(GVL, where=f"PIN='{pid}'")[0]); print(pid, dims(g))
