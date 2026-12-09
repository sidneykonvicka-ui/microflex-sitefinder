"""Rank viable off-market parcels (no asking price): entitlement, fit, sewer, distance to growth node, site issues.
Usage: python src/offmarket_rank.py data/offmarket  -> top.csv (top 40)"""
import sys
from pathlib import Path
import pandas as pd


def score(r):
    f = str(r.get("flags") or ""); s = 0
    s += 30 if r.use_verdict == "by_right" else 14 if r.use_verdict == "special_exception" else 12
    fit = r.fit_sf
    if pd.notna(fit): s += 15 if 35000 <= fit <= 60000 else 12 if fit > 60000 else 6 if fit >= 30000 else 0
    s += 12 if isinstance(r.sewer_250ft, str) and r.sewer_250ft else 7 if isinstance(r.get("sewer_district"), str) and r.get("sewer_district") else 0
    mi = r.node_mi
    s += 15 if mi <= 1 else 11 if mi <= 2 else 6 if mi <= 3 else 2
    fw = (r.sfha_share or 0) + (r.nwi_share or 0)
    s -= 12 if fw > 0.25 else 6 if fw > 0.10 else 0
    if "SF of buildings" in f: s -= 3
    if (r.compactness or 1) < 0.3: s -= 5
    return s


folder = Path(sys.argv[1])
k = pd.read_csv(folder / "viable.csv")
k["fit_est"] = k.fit_sf
k["score"] = k.apply(score, axis=1)
k = k.sort_values(["score", "fit_sf"], ascending=False)
k.head(40).to_csv(folder / "top.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 50)
print(k.head(40)[["score", "county", "pid", "address", "city", "gis_acres", "zoning_map", "jurisdiction", "use_verdict", "fit_sf",
                  "sewer_250ft", "sewer_district", "node", "node_mi", "owner", "years_held", "flags"]].to_string())
