"""Score viable listings and pick the top N for the Andy document.

Usage: python src/top20.py data/costar/b [N]
Writes <folder>/top.csv. Score (0-100) favours verified entitlement and utilities, a 35-60K SF fit,
low land cost per buildable SF, growth submarkets, and stale listings (negotiable).
"""
import sys
from pathlib import Path
import pandas as pd

GROWTH = {"Lexington", "Cayce/West Columbia", "Dutch Fork/Irmo", "Northeast Columbia", "St Andrews", "Greer/Taylors",
          "Pelham Road", "Pelham/I-85", "Woodruff/I-385 Corridor", "Mauldin/Fountain", "Rt 101 Corridor", "Rt 290 Corridor",
          "North Side/Rt 9 Corridor", "Lower Spartanburg County", "West Side", "Western Greenville County", "Travelers Rest"}
OUTLYING = {"Kershaw County", "Laurens County", "Union County", "Fairfield County", "Outlying Calhoun County",
            "Outlying Lexington County", "Upper Spartanburg County"}


def score(r):
    f = str(r.get("flags") or "")
    checked = r["county"] in ("Lexington", "Greenville") and pd.notna(r.get("gis_acres"))
    s, why = 0, []
    # entitlement evidence
    if checked and r.get("use_verdict") == "by_right": s += 30; why.append("use allowed by right (code read)")
    elif checked and r.get("use_verdict") == "special_exception": s += 14; why.append("special exception needed")
    elif checked: s += 12; why.append("municipal code not read")
    else:
        bad = "may not allow" in f
        s += 4 if bad else 9; why.append("zoning from listing only" + (" (looks residential/PD)" if bad else ""))
    # buildable area
    fit = r.get("fit_est")
    if pd.isna(fit) and pd.notna(r.get("costar_acres")): fit = r["costar_acres"] * 43560 * 0.27  # unchecked: typical clean-site ratio
    if pd.notna(fit):
        s += 15 if 35000 <= fit <= 60000 else 12 if fit > 60000 else 6 if fit >= 30000 else 0
    # land cost per buildable SF
    lp = r["price"] / min(fit, 60000) if pd.notna(r.get("price")) and pd.notna(fit) and fit else None
    s += 5 if lp is None else 20 if lp <= 15 else 16 if lp <= 25 else 11 if lp <= 35 else 6 if lp <= 45 else 2 if lp <= 60 else 0
    # sewer
    if checked:
        s += 10 if "main within" in str(r.get("sewer")) else 6 if "district" in str(r.get("sewer")) else 0
    else:
        s += 3
    # location
    s += 10 if r["submarket"] in GROWTH else -6 if r["submarket"] in OUTLYING else 4
    # site issues
    fw = (r.get("sfha_share") or 0) + (r.get("nwi_share") or 0)
    if fw > 0.25: s -= 12
    elif fw > 0.10: s -= 6
    if "SF of buildings" in f: s -= 3
    if "carve-out" in f: s -= 3
    if "assemblage" in f: s -= 3
    if (r.get("days_on_market") or 0) > 700: s += 3
    return s, lp, fit, "; ".join(why)


def main(folder, n=20):
    folder = Path(folder)
    k = pd.read_csv(folder / "viable.csv")
    # reuse the workbook's derived columns
    scale = (k.listing_acres / k.gis_acres).where(k.gis_acres > k.listing_acres * 1.25, 1.0)
    k["fit_est"] = (k.fit_sf * scale).round(-2)
    k["sewer"] = k.apply(lambda r: (f"main within 250 ft: {r.sewer_250ft}" if isinstance(r.sewer_250ft, str) and r.sewer_250ft
                                    else (f"district: {r.sewer_district}" if isinstance(r.get("sewer_district"), str) and r.get("sewer_district") else "")), axis=1)
    res = k.apply(lambda r: pd.Series(score(r), index=["score", "land_per_sf", "fit_used", "basis"]), axis=1)
    k = pd.concat([k, res], axis=1)
    k = k.sort_values("score", ascending=False)
    k = k.drop_duplicates(subset=["parcel_ids"], keep="first") if k.parcel_ids.notna().any() else k
    k = pd.concat([k[k.parcel_ids.notna()].drop_duplicates("parcel_ids"), k[k.parcel_ids.isna()]]).sort_values("score", ascending=False)
    k.head(n + 15).to_csv(folder / "top.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 60)
    print(k.head(n + 15)[["score", "address", "city", "county", "submarket", "costar_acres", "price", "price_per_acre",
                          "fit_used", "land_per_sf", "basis", "flags"]].to_string())


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 20)
