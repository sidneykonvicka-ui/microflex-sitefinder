"""Cross-run memory for the site pipeline (SQLite, one file, no server).

Every fact is stored as an *observation*: (site, field, value, source, source_date, evidence class).
Nothing is overwritten. The "current" view of a site is derived, and the diff between runs is what
gets reported: new sites, price/status changes, conflicting sources, and sites re-surfacing after
a recorded decision.
"""
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "data" / "sites.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS site (
  site_id TEXT PRIMARY KEY,            -- '<county>:<parcel id>' e.g. 'lexington:005424-01-008'
  market TEXT, county TEXT, parcel_id TEXT, address TEXT,
  first_seen TEXT, last_seen TEXT
);
CREATE TABLE IF NOT EXISTS observation (
  site_id TEXT, field TEXT, value TEXT,
  source TEXT,                         -- URL or service endpoint
  source_date TEXT,                    -- date the source says it is current (not the run date)
  evidence TEXT CHECK (evidence IN ('verified','broker_claim','inference','unknown')),
  run_date TEXT,
  PRIMARY KEY (site_id, field, source, value)
);
CREATE TABLE IF NOT EXISTS decision (
  site_id TEXT, decided_on TEXT, decision TEXT CHECK (decision IN ('pursue','watch','pass','sent_to_broker')),
  reason TEXT, revisit_if TEXT,        -- e.g. 'price < 450000' or 'rezoned'
  by_whom TEXT
);
"""


def connect():
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    return con


def observe(con, site_id, field, value, source, source_date, evidence, run_date=None):
    run_date = run_date or date.today().isoformat()
    con.execute("INSERT OR IGNORE INTO observation VALUES (?,?,?,?,?,?,?)",
                (site_id, field, json.dumps(value), source, source_date, evidence, run_date))


def conflicts(con):
    """Fields where different sources currently disagree (e.g. two asking prices, zoning ID vs RD)."""
    q = """SELECT site_id, field, GROUP_CONCAT(value || ' @ ' || source || ' (' || COALESCE(source_date,'?') || ')', ' | ')
           FROM observation GROUP BY site_id, field HAVING COUNT(DISTINCT value) > 1"""
    return con.execute(q).fetchall()


def changes_since(con, since):
    """New values first seen in runs after `since` for sites we already knew about."""
    q = """SELECT o.site_id, o.field, o.value, o.source, o.run_date FROM observation o
           JOIN site s USING (site_id) WHERE o.run_date > ? AND s.first_seen <= ?
           AND o.field IN ('asking_price','status','zoning','owner','last_sale')"""
    return con.execute(q, (since, since)).fetchall()


def resurfaced(con):
    """Sites with a 'pass' decision that have new observations after the decision date."""
    q = """SELECT d.site_id, d.decided_on, d.reason, d.revisit_if, MAX(o.run_date)
           FROM decision d JOIN observation o USING (site_id)
           WHERE d.decision='pass' AND o.run_date > d.decided_on GROUP BY d.site_id"""
    return con.execute(q).fetchall()


def load_pilot(path):
    """Seed the store from the pilot's leads.json."""
    con = connect()
    for s in json.loads(Path(path).read_text()):
        sid = f"{s['county']}:{s['parcel_id']}"
        con.execute("INSERT OR IGNORE INTO site VALUES (?,?,?,?,?,?,?)",
                    (sid, s["market"], s["county"], s["parcel_id"], s["address"], s["run_date"], s["run_date"]))
        for o in s["observations"]:
            observe(con, sid, o["field"], o["value"], o["source"], o.get("source_date"), o["evidence"], s["run_date"])
    con.commit()
    return con


if __name__ == "__main__":
    con = load_pilot(sys.argv[1])
    print("conflicts:")
    for row in conflicts(con):
        print("  ", row)
