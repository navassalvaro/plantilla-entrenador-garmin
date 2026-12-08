"""Prepara los datos compactos que usa el dashboard (data/dashboard.json).

Lee data/daily.csv y data/activities.csv. Sin red. El JSON se incrusta en la
página del dashboard entre los marcadores /*DATA*/ y /*END*/.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SINCE_DAILY = (datetime.now(timezone.utc) - timedelta(days=200)).strftime("%Y-%m-%d")


def rows(name):
    with (ROOT / "data" / name).open() as f:
        return list(csv.DictReader(f))


def n(v, nd=1):
    if v in (None, ""):
        return None
    x = round(float(v), nd)
    return int(x) if nd == 0 else x


def main() -> None:
    daily = [
        [r["date"], n(r["rhr"], 0), n(r["hrv_night"], 0), n(r["hrv_7d"], 0), n(r["hrv_base_low"], 0),
         n(r["hrv_base_high"], 0), n(r["sleep_h"], 2), n(r["bb_high"], 0), n(r["weight_kg"], 1)]
        for r in rows("daily.csv") if r["date"] >= SINCE_DAILY
    ]
    sport = {"swim": "S", "bike": "B", "run": "R", "strength": "F"}
    acts = []
    for r in rows("activities.csv"):
        if not r["min"] or float(r["min"]) < 3:
            continue  # grabaciones vacías o arrancadas por error
        acts.append([
            r["date"], (r["start"] or "")[11:16], sport.get(r["sport"], "O"), r["name"],
            n(r["min"]), n(r["moving_min"]), n(r["km"], 2), n(r["avg_hr"], 0), n(r["max_hr"], 0),
            n(r["trimp"]), *[n(r[f"z{z}_min"]) for z in range(1, 6)],
            n(r["feel"], 0), n(r["rpe"], 0), n(r["elev_m"], 0),
        ])
    out = {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "dcols": ["date", "rhr", "hrv", "hrv7", "lo", "hi", "sleep", "bb", "kg"],
        "acols": ["date", "time", "sp", "name", "min", "mov", "km", "hr", "hrmax", "trimp",
                  "z1", "z2", "z3", "z4", "z5", "feel", "rpe", "elev"],
        "daily": daily,
        "acts": acts,
    }
    (ROOT / "data" / "dashboard.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(f"dashboard.json: {len(daily)} días, {len(acts)} sesiones")


if __name__ == "__main__":
    main()
