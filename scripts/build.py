"""Convierte lo descargado en dos tablas limpias que se leen de un vistazo:

    data/daily.csv       una fila por día: sueño, HRV, pulso en reposo, Body Battery, estrés, peso, VO2máx
    data/activities.csv  una fila por sesión: deporte, duración, distancia, pulso, carga, sensación y RPE

No necesita red: solo lee data/raw/ y data/activities/. Los nombres de campo de
Garmin se buscan en cualquier nivel del JSON, así que si Garmin mueve un dato de
sitio se sigue encontrando; si desaparece, la columna queda vacía y nada falla.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
ACT = ROOT / "data" / "activities"

_CFG = json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text())
HR_MAX = _CFG.get("hr_max") or 190  # máxima registrada (config.json)
HR_REST_DEFAULT = _CFG.get("hr_rest") or 55  # pulso en reposo de referencia (config.json)


def walk(obj):
    """Recorre todos los diccionarios anidados."""
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)


def pick(obj, *paths):
    """Primer valor no vacío de las rutas dadas ('a.b.c'), buscando 'a' a cualquier profundidad."""
    for path in paths:
        first, *rest = path.split(".")
        for d in walk(obj):
            if first not in d:
                continue
            v = d[first]
            for part in rest:
                v = v.get(part) if isinstance(v, dict) else None
            if v not in (None, "", [], {}):
                return v
    return None


def load_jsonl(name: str) -> dict[str, object]:
    path = RAW / f"{name}.jsonl"
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            out[row["day"]] = row["data"]
    return out


def num(v, scale=1.0, nd=1):
    try:
        return round(float(v) * scale, nd)
    except (TypeError, ValueError):
        return None


def build_daily() -> dict[str, dict]:
    sets = {n: load_jsonl(n) for n in (
        "daily_summaries", "sleep_summaries", "sleep_detail", "hrv_summaries",
        "body_battery", "stress", "vo2max", "weight")}
    days = sorted(set().union(*[s.keys() for s in sets.values()]))
    rows = {}
    for d in days:
        ds, ss, sd = sets["daily_summaries"].get(d), sets["sleep_summaries"].get(d), sets["sleep_detail"].get(d)
        hrv, bb, st = sets["hrv_summaries"].get(d), sets["body_battery"].get(d), sets["stress"].get(d)
        vo, wt = sets["vo2max"].get(d), sets["weight"].get(d)
        sleep = {"detail": sd, "summary": ss}  # primero la noche detallada; lo que falte, del resumen
        weights = [w for w in (wt or []) if pick(w, "weight") is not None]
        rows[d] = {
            "date": d,
            "rhr": pick(ds, "heartRate.restingValue", "restingHeartRate") or pick(sleep, "restingHeartRate"),
            "hrv_night": pick(hrv, "lastNightAvg") or pick(sleep, "avgOvernightHrv"),
            "hrv_7d": pick(hrv, "weeklyAvg"),
            "hrv_status": pick(hrv, "status") or pick(sleep, "hrvStatus"),
            "hrv_base_low": pick(hrv, "baseline.balancedLow", "balancedLow"),
            "hrv_base_high": pick(hrv, "baseline.balancedUpper", "balancedUpper"),
            "sleep_h": num(pick(sleep, "sleepTimeSeconds"), 1 / 3600, 2),
            "deep_h": num(pick(sleep, "deepSleepSeconds"), 1 / 3600, 2),
            "rem_h": num(pick(sleep, "remSleepSeconds"), 1 / 3600, 2),
            "awake_min": num(pick(sleep, "awakeSleepSeconds"), 1 / 60, 0),
            "sleep_score": pick(sleep, "sleepScores.overall.value", "overallSleepScore.value", "sleepScore"),
            "bb_high": pick(ds, "bodyBattery.maxValue", "bodyBatteryHighestValue"),
            "bb_low": pick(ds, "bodyBattery.minValue", "bodyBatteryLowestValue"),
            "bb_charged": pick(ds, "bodyBattery.chargedValue", "bodyBatteryChargedValue") or pick(bb, "charged"),
            "stress_avg": pick(ds, "stress.avgLevel", "averageStressLevel") or pick(st, "overallStressLevel"),
            "steps": pick(ds, "movement.steps.value", "totalSteps"),
            "weight_kg": num(pick(weights[-1], "weight"), 1 / 1000, 1) if weights else None,
            "body_fat": pick(weights[-1], "bodyFat") if weights else None,
            "vo2_run": pick(vo, "generic.vo2MaxPreciseValue", "generic.vo2MaxValue"),
            "vo2_bike": pick(vo, "cycling.vo2MaxPreciseValue", "cycling.vo2MaxValue"),
        }
    return rows


SPORT = {
    "running": "run", "treadmill_running": "run", "trail_running": "run", "track_running": "run",
    "cycling": "bike", "road_biking": "bike", "indoor_cycling": "bike", "virtual_ride": "bike", "gravel_cycling": "bike",
    "lap_swimming": "swim", "open_water_swimming": "swim", "swimming": "swim",
    "strength_training": "strength",
}


def trimp(minutes, avg_hr, hr_rest):
    """TRIMP de Banister: carga de la sesión a partir de duración y pulso medio."""
    if not minutes or not avg_hr or avg_hr <= hr_rest:
        return None
    x = (avg_hr - hr_rest) / (HR_MAX - hr_rest)
    return round(minutes * x * 0.64 * math.exp(1.92 * x), 1)


def build_activities(daily: dict[str, dict]) -> list[dict]:
    out = []
    for path in sorted(ACT.glob("*.json")):
        a = json.loads(path.read_text())
        item, det = a.get("list_item") or {}, a.get("detail") or {}
        both = {"i": item, "d": det}
        day = (pick(item, "startTimeLocal") or "")[:10]
        type_key = pick(item, "activityType.typeKey") or pick(det, "activityTypeDTO.typeKey") or ""
        minutes = num(pick(both, "duration"), 1 / 60, 1)
        avg_hr = pick(both, "averageHR", "averageHr")
        rest = (daily.get(day) or {}).get("rhr") or HR_REST_DEFAULT
        rpe = pick(det, "directWorkoutRpe", "workoutRpe")
        sport = SPORT.get(type_key, "other")
        speed = pick(both, "averageSpeed")
        dist = pick(both, "distance")
        pace = None
        if speed:
            if sport == "run":
                pace = round(1000 / float(speed) / 60, 2)  # min/km
            elif sport == "swim":
                pace = round(100 / float(speed) / 60, 2)  # min/100 m
        out.append({
            "id": pick(item, "activityId") or path.stem,
            "date": day,
            "start": pick(item, "startTimeLocal"),
            "sport": sport,
            "type": type_key,
            "name": pick(item, "activityName"),
            "min": minutes,
            "moving_min": num(pick(both, "movingDuration"), 1 / 60, 1),
            "km": num(dist, 1 / 1000, 2),
            "pace": pace,
            "kmh": num(speed, 3.6, 1) if sport == "bike" else None,
            "avg_hr": avg_hr,
            "max_hr": pick(both, "maxHR", "maxHr"),
            "elev_m": num(pick(both, "elevationGain"), 1, 0),
            "avg_w": pick(both, "avgPower", "averagePower"),
            "np_w": pick(both, "normPower", "normalizedPower"),
            "te_aer": pick(both, "aerobicTrainingEffect", "trainingEffect"),
            "te_ana": pick(both, "anaerobicTrainingEffect"),
            "garmin_load": num(pick(both, "activityTrainingLoad"), 1, 0),
            "trimp": trimp(minutes, avg_hr, rest),
            **{f"z{z}_min": num(pick(item, f"hrTimeInZone_{z}"), 1 / 60, 1) for z in range(1, 6)},
            "swolf": pick(both, "averageSwolf", "averageSWOLF"),
            "lengths": pick(both, "activeLengths", "numberOfActiveLengths"),
            "feel": pick(det, "directWorkoutFeel", "workoutFeel"),  # 0 muy mal … 100 muy bien
            "rpe": round(rpe / 10) if isinstance(rpe, (int, float)) and rpe > 10 else rpe,  # escala 1-10
            "notes": pick(det, "description"),
        })
    out.sort(key=lambda r: (r["start"] or "", str(r["id"])))
    return out


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    daily = build_daily()
    acts = build_activities(daily)
    write_csv(ROOT / "data" / "daily.csv", list(daily.values()))
    write_csv(ROOT / "data" / "activities.csv", acts)
    print(f"daily.csv: {len(daily)} días · activities.csv: {len(acts)} sesiones")


if __name__ == "__main__":
    main()
