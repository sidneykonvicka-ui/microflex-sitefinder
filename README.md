# MicroFlex site finder

Finds and screens land for MicroFlex buildings: about 1,000 SF climate-controlled units with a private
restroom, roll-up door and included parking, leased short-term to trades, makers, e-commerce sellers,
studios and small gyms. Pilot markets: Columbia (Lexington County) and Greenville-Spartanburg (Greenville County), SC.

Research for licensed-broker follow-up. Availability, price and willingness to sell are unknown unless a source is cited.

## What a site needs
- 2.5–6 gross acres; 35–60K SF of buildings
- Zoning that allows the use **by right** at that address (read from the adopted code, not the parcel record)
- Public water and sewer at or near the site
- Room for parking after setbacks and buffers
- Near growth: rooftops, retail corridors, arterials

## Pipeline
| Step | Script | Output |
|---|---|---|
| Off-market screen | `src/screen_lexington.py`, `src/screen_greenville.py` | `data/<county>/candidates.csv` |
| Triage score | `src/rank.py` | `data/<county>/ranked.csv` |
| Constraints (flood, wetlands, relief, shape) | `src/enrich.py <county> <ids...>` | stdout JSON |
| Jurisdiction + street class (Lexington) | `src/zoning_lex.py`, `src/neighbors_lex.py` | `data/lexington/*.json` |
| Code test-fit (setbacks, buffers, parking) | `src/testfit.py` | `data/testfit.json` |
| Aerials | `src/aerial.py` | `report/img/` |
| Evidence store | `src/state.py`, `src/build_leads.py`, `src/zoning_findings.py` | `data/sites.db` |
| Report | `report/index.html` | published page |

Every fact in `data/sites.db` carries a source, a date and an evidence class
(verified, broker_claim, inference, unknown). `python src/state.py data/leads.json` prints conflicts.

## Codes read (Dec 2026)
- Lexington County Zoning Ordinance 26-03 (6/23/2026): Sec. 21.31 uses, 22.02 street access, 23.60 buffers
- Greenville County Zoning Ordinance (amended through 10/6/2026): Table 6.1, Table 7.3, Table 12.1, Sec. 12:9
- City of Simpsonville Zoning Ordinance (Dec 2024 print): Sec. 2.10, use and parking tables, 4.9.6
- City of Greer UDO (Sept 2025 edition): Table 2.2.4, use table, Sec. 6.4

## Network hosts needed
maps.lex-co.com, www.gcgis.org, fwspublicservices.wim.usgs.gov, server.arcgisonline.com, geocoding.geo.census.gov,
plus the code sites above (lex-co.sc.gov, greenvillecounty.org, simpsonville.com, core-docs.s3.us-east-1.amazonaws.com).
