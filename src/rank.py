"""Rank screened parcels: distance to named growth nodes + utility evidence + basis signals.
This is a triage score for deciding what a human looks at first, not a valuation."""
import csv
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

NODES = {
    "lexington": {
        "Lexington town ctr (US-378/SC-6)": (33.9815, -81.2365),
        "Red Bank (SC-6/Platt Springs)": (33.9320, -81.2260),
        "Oak Grove / Sunset Blvd at I-20": (33.9930, -81.1680),
        "Irmo / Lake Murray Blvd at I-26": (34.0700, -81.1750),
        "Chapin (I-26 Exit 91)": (34.1650, -81.3480),
        "Gilbert / US-1 west": (33.9230, -81.3940),
    },
    "greenville": {
        "Woodruff Rd / Five Forks": (34.8100, -82.2400),
        "Pelham Rd / SC-14 / I-85": (34.8600, -82.2300),
        "Greer SC-14 / Wade Hampton": (34.9250, -82.2250),
        "Simpsonville (I-385 / Fairview)": (34.7300, -82.2550),
        "Fountain Inn (I-385 Exit 23)": (34.6900, -82.2050),
        "Mauldin (Butler Rd / I-385)": (34.7800, -82.3000),
        "Taylors (Wade Hampton / Hwy 29)": (34.9200, -82.3000),
        "Travelers Rest (US-25)": (34.9670, -82.4430),
        "Piedmont / SC-20 at I-85": (34.7850, -82.4300),
        "Berea / White Horse Rd": (34.8800, -82.4500),
    },
}


def miles(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def nearest(county, lat, lon):
    return min(((miles((lat, lon), xy), n) for n, xy in NODES[county].items()))


def score(county, a):
    d, node = nearest(county, float(a["LAT"]), float(a["LON"]))
    acres = float(a.get("Acres") or a.get("TACRES") or 0)
    s = max(0, 40 - 10 * d)                          # proximity to growth node, 0–40
    s += 15 if 2.8 <= acres <= 4.5 else 8           # size sweet spot
    if county == "lexington":
        s += 20 if a["SEWER_WITHIN_250FT"] else 0
        s += 5 if a["WATER_WITHIN_250FT"] else 0
        s += 10 if a["Zoning"] in ("ID", "GC", "C2", "C3", "LM", "LC") else 0
        s += 5 if "COMMERCIAL" in a["PropTypeDesc"] else 0
    else:
        sfha = float(a.get("SFHA_SHARE") or 0)
        s += 20 * (1 - min(1, sfha * 2))
        s += 10 if "METRO" in (a.get("SEWER_DISTRICT") or "").upper() else 0
        s += 10 if a["ZONING"] in ("I-1", "S-1", "ML", "C-3", "C-2", "BTD", "B-I") else 4
    return round(s, 1), round(d, 2), node


def main(county):
    src = ROOT / "data" / county / "candidates.csv"
    rows = list(csv.DictReader(open(src)))
    for a in rows:
        a["SCORE"], a["MILES_TO_NODE"], a["NEAREST_NODE"] = score(county, a)
    rows.sort(key=lambda a: -a["SCORE"])
    out = ROOT / "data" / county / "ranked.csv"
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return rows


if __name__ == "__main__":
    for r in main(sys.argv[1])[: int(sys.argv[2]) if len(sys.argv) > 2 else 30]:
        keys = ["SCORE", "MILES_TO_NODE", "NEAREST_NODE"]
        keys += (["TMS", "Acres", "Zoning", "PropTypeDesc", "PropAddr_Num", "PropAddr_Str", "Owner", "MktTotal",
                  "SaleDate", "SalePrice", "SEWER_WITHIN_250FT", "LAT", "LON"] if sys.argv[1] == "lexington" else
                 ["PIN", "TACRES", "ZONING", "ZJURIS", "STRNUM", "LOCATE", "OWNAM1", "FAIRMKTVAL", "DEEDDATE",
                  "SLPRICE", "SFHA_SHARE", "SEWER_DISTRICT", "FUTURE_LAND_USE", "LAT", "LON"])
        print(" | ".join(str(r.get(k, ""))[:30] for k in keys))
