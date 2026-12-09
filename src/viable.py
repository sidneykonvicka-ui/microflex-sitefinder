"""Keep only viable listings from a screened CoStar export; when unsure, keep.

Usage: python src/viable.py data/costar/b            (reads analysis.csv there, writes viable.csv + removed.csv)
       add --fit to test-fit every kept Lexington/Greenville parcel first (writes testfit.json there).

Dropped only on a definite fail: CoStar says not for sale; under 2.3 ac or over 15 ac; over $800K/ac; and, where the
county record was checked (Lexington, Greenville): use not allowed by the code, over 3,000 SF of buildings, over 35%
flood/wetland or under 2.3 usable acres, or a code test-fit under 30,000 SF. Everything else is kept with flags.
"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

RESIDENTIALISH = ("RU", "RM", "RS", "R-", "RESIDENTIAL", "PUD", "PD", "PDD")


def setbacks(r):
    """(front, side, extra-near-houses) by jurisdiction/district; assumptions labelled in the note."""
    j, z = str(r.jurisdiction), str(r.zoning_map)
    if r.county == "Lexington":
        if j.startswith("Lexington County"): return 20, 10, 75, "County: no buffer next to intensive districts; 75 ft next to houses/Restrictive districts"
        return 25, 15, 0, f"{j}: code not read; 25/15 assumed"
    if j == "Greenville County":
        if z in ("I-1", "I-2"): return 50, 25, 0, f"County {z}: 50 front, 25 side/rear"
        if z == "S-1": return 45, 25, 0, "County S-1: 45/25"
        if z == "UNZONED": return 20, 10, 0, "Unzoned: 20/10 practical"
        return 25, 15, 0, f"County {z}: 25/15 assumed"
    if j == "City of Simpsonville": return 20, 20, 0, "Simpsonville: 20/20"
    if j == "City of Greer": return 50, 25, 0, "Greer: 50/25"
    return 25, 15, 0, f"{j} {z}: code not read; 25/15 assumed"


def fit_one(args):
    import testfit
    county, pid, f, s, res, note, out = args
    try:
        return testfit.run([(county, pid, f, s, res, note)], out)[0]
    except Exception as e:  # noqa: BLE001
        return {"parcel": pid, "fit_sf": None, "note": f"fit failed: {e}"[:120]}


def decide(r, fit):
    drop, flags = [], []
    ac = r.listing_acres
    if r.status == "N": drop.append("CoStar: not currently for sale")
    if pd.notna(ac) and ac < 2.3: drop.append(f"{ac} ac: too small")
    if pd.notna(ac) and ac > 15: drop.append(f"{ac} ac: too large for a carve-out")
    elif pd.notna(ac) and ac > 8.5: flags.append(f"{ac} ac: needs a carve-out")
    ppa = r.price_per_acre
    if pd.notna(ppa) and ppa > 800000: drop.append(f"${ppa/1e3:.0f}K/ac")
    elif pd.notna(ppa) and ppa > 500000: flags.append(f"${ppa/1e3:.0f}K/ac: over the $500K screen")
    if pd.isna(r.price): flags.append("unpriced")
    checked = r.county in ("Lexington", "Greenville") and pd.notna(getattr(r, "gis_acres", None))
    if checked:
        if r.use_verdict == "rezoning": drop.append(str(r.use_note))
        elif r.use_verdict == "special_exception": flags.append(str(r.use_note))
        elif r.use_verdict == "not_read": flags.append(str(r.use_note))
        if (r.built_sf or 0) > 3000: drop.append(f"{int(r.built_sf):,} SF of buildings on site")
        elif (r.built_sf or 0) > 1500: flags.append(f"{int(r.built_sf):,} SF of buildings on site")
        con = (r.sfha_share or 0) + (r.nwi_share or 0)
        if con > 0.35: drop.append(f"{con:.0%} flood/wetland")
        elif con > 0.10: flags.append(f"{con:.0%} flood/wetland")
        if pd.notna(r.usable_acres_est) and r.usable_acres_est < 2.3 and not (isinstance(r.acreage_note, str) and r.acreage_note):
            drop.append(f"{r.usable_acres_est} usable ac")
        if isinstance(r.acreage_note, str) and r.acreage_note: flags.append(r.acreage_note)
        if r.county == "Lexington" and not (isinstance(r.sewer_250ft, str) and r.sewer_250ft): flags.append("no sewer main within 250 ft in county data")
        if r.county == "Greenville" and not (isinstance(r.sewer_district, str) and r.sewer_district): flags.append("not in a sewer district")
        if fit is not None:
            if fit < 30000: drop.append(f"only ~{fit:,} SF fits after setbacks")
            elif fit < 35000: flags.append(f"~{fit:,} SF fits (just under 35K)")
    else:
        if r.county in ("Lexington", "Greenville"): flags.append("not matched to a county parcel: check by hand")
        else: flags.append("listing-only county: zoning, utilities and flood not checked")
        z = str(r.listed_zoning or "").upper()
        if any(z.startswith(k) or k == z for k in RESIDENTIALISH) or r.secondary_type == "Residential":
            flags.append(f"listing zoning '{r.listed_zoning}' / type {r.secondary_type}: may not allow the use")
        if "UNZONED" in z.replace(" ", ""): flags.append("listed as unzoned")
    return drop, flags


def main(folder, do_fit):
    folder = Path(folder)
    A = pd.read_csv(folder / "analysis.csv")
    fits = {}
    if do_fit:
        pre = [r for r in A.itertuples(index=False) if r.county in ("Lexington", "Greenville") and pd.notna(r.gis_acres)
               and not decide(r, None)[0]]
        jobs = []
        for i, r in enumerate(pre):
            f, s, res, note = setbacks(r)
            jobs.append(("lexington" if r.county == "Lexington" else "greenville", r.parcel_ids.replace(" ", ""), f, s, res,
                         note, f"/tmp/claude-0/s/932710149544/scratchpad/tf_{folder.name}_{i}.json"))
        print("test-fitting", len(jobs), "parcels", flush=True)
        with ProcessPoolExecutor(6) as ex:
            for j, res in zip(jobs, ex.map(fit_one, jobs)):
                fits[j[1]] = res
        json.dump(list(fits.values()), open(folder / "testfit.json", "w"), indent=1)
    elif (folder / "testfit.json").exists():
        fits = {f"{r['parcel']}".replace(" ", ""): r for r in json.load(open(folder / "testfit.json"))}
    keep, gone = [], []
    for r in A.itertuples(index=False):
        tf = fits.get(str(r.parcel_ids).replace(" ", ""), {})
        drop, flags = decide(r, tf.get("fit_sf"))
        rec = r._asdict(); rec.update(fit_sf=tf.get("fit_sf"), fit_buildings=tf.get("buildings"), fit_note=tf.get("note"),
                                      flags="; ".join(flags), dropped_because="; ".join(drop))
        (gone if drop else keep).append(rec)
    pd.DataFrame(keep).to_csv(folder / "viable.csv", index=False)
    pd.DataFrame(gone).to_csv(folder / "removed.csv", index=False)
    print(len(keep), "kept;", len(gone), "removed")


if __name__ == "__main__":
    main(sys.argv[1], "--fit" in sys.argv)
