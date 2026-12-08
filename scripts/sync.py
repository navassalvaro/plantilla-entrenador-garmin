"""Descarga tus datos de Garmin Connect (Personal API oficial) al repo.

Uso:
    python scripts/sync.py            # últimos 14 días (lo que hace el cron)
    python scripts/sync.py --days 365 # carga inicial de historial

La clave se lee de la variable de entorno GARMIN_PERSONAL_API_KEY
(en GitHub Actions viene de un Secret; nunca se escribe en el repo).

Guarda las respuestas tal cual en data/raw/ (una línea JSON por día y
conjunto de datos, actualizándose si Garmin corrige un día) y el detalle
de cada actividad en data/activities/<id>.json.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

from garmin_personal_api import GarminPersonalApiClient, HttpError, PersonalApiAuthenticator

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
ACT = ROOT / "data" / "activities"
CHUNK_DAYS = 28  # trozos de fechas por petición, por si la API limita el rango
PAUSE = 0.7  # segundos entre peticiones: Garmin permite unas 100 por minuto

DATE_KEYS = ("calendarDate", "date", "summaryDate", "calendarDateStr")


def chunks(start: date, end: date, size: int = CHUNK_DAYS):
    cur = start
    while cur <= end:
        stop = min(cur + timedelta(days=size - 1), end)
        yield cur, stop
        cur = stop + timedelta(days=1)


def find_records(resp) -> list[dict]:
    """Devuelve la lista de registros diarios de una respuesta, sea cual sea su forma."""
    if isinstance(resp, list):
        return [r for r in resp if isinstance(r, dict)]
    if isinstance(resp, dict):
        for value in resp.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return value
    return []


def record_date(rec: dict) -> str | None:
    for k in DATE_KEYS:
        v = rec.get(k)
        if isinstance(v, str) and len(v) >= 10:
            return v[:10]
    for k in ("startTimestampLocal", "startTimeLocal"):
        v = rec.get(k)
        if isinstance(v, str) and len(v) >= 10:
            return v[:10]
    # Algunos datos (VO2máx) traen la fecha dentro de un subobjeto.
    for v in rec.values():
        if isinstance(v, dict) and (d := record_date(v)):
            return d
    return None


def upsert(name: str, by_day: dict[str, object]) -> int:
    """Mezcla registros {fecha: dato} en data/raw/<name>.jsonl, una línea por día."""
    if not by_day:
        return 0
    path = RAW / f"{name}.jsonl"
    current: dict[str, object] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                current[row["day"]] = row["data"]
    current.update(by_day)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for day in sorted(current):
            f.write(json.dumps({"day": day, "data": current[day]}, ensure_ascii=False, sort_keys=True) + "\n")
    return len(by_day)


def call(fn, *args, **kwargs):
    """Llama a la API. Si Garmin pide esperar (límite por minuto), espera y repite;
    si un conjunto de datos falla por otra causa, avisa y sigue con los demás."""
    for attempt in range(6):
        try:
            out = fn(*args, **kwargs)
            time.sleep(PAUSE)
            return out
        except HttpError as e:
            if e.status_code == 429 and attempt < 5:
                try:
                    wait = float(json.loads(e.response_text).get("retryInSeconds", 15))
                except (ValueError, AttributeError):
                    wait = 15
                time.sleep(wait + 2)
                continue
            print(f"  aviso: {fn.__name__}{args} -> HTTP {e.status_code}: {e.response_text[:200]}", file=sys.stderr)
            time.sleep(PAUSE)
            return None
    return None


def sync_ranges(c: GarminPersonalApiClient, start: date, end: date) -> None:
    """Conjuntos de datos que la API sirve por rango de fechas."""
    ranged = {
        "daily_summaries": c.get_daily_summaries,
        "sleep_summaries": c.get_daily_sleep_summaries,
        "hrv_summaries": c.get_daily_hrv_summaries,
        "body_battery": c.get_daily_body_battery,
        "stress": c.get_daily_stress,
        "vo2max": c.get_daily_vo2_max,
    }
    for name, fn in ranged.items():
        total = 0
        for a, b in chunks(start, end):
            resp = call(fn, a, b)
            recs = find_records(resp)
            by_day = {d: r for r in recs if (d := record_date(r))}
            if resp and not recs:
                # Forma desconocida: se guarda entera para revisarla, sin perder nada.
                dump = RAW / "unparsed" / f"{name}_{a}_{b}.json"
                dump.parent.mkdir(parents=True, exist_ok=True)
                dump.write_text(json.dumps(resp, ensure_ascii=False, indent=1))
            total += upsert(name, by_day)
        print(f"{name}: {total} días")

    # Peso: viene como lista de pesajes; nos quedamos con todos los de cada día.
    total = 0
    for a, b in chunks(start, end):
        resp = call(c.get_weight_measurements, a, b)
        by_day: dict[str, list] = {}
        for rec in find_records(resp):
            if (d := record_date(rec)):
                by_day.setdefault(d, []).append(rec)
        total += upsert("weight", by_day)
    print(f"weight: {total} días")


def sync_sleep_detail(c: GarminPersonalApiClient, start: date, end: date) -> None:
    """Sueño noche a noche (fases, puntuación, FC y HRV nocturnas). Solo los últimos días del rango."""
    by_day = {}
    d = max(start, end - timedelta(days=13))
    while d <= end:
        resp = call(c.get_daily_sleep, d)
        if resp:
            by_day[d.isoformat()] = resp
        d += timedelta(days=1)
    print(f"sleep_detail: {upsert('sleep_detail', by_day)} noches")


def sync_activities(c: GarminPersonalApiClient, start: date, end: date, refresh_days: int = 3) -> None:
    """Lista de actividades y detalle de cada una (aquí van la sensación y el RPE que marcas al acabar)."""
    ACT.mkdir(parents=True, exist_ok=True)
    found = []
    page = 0
    while True:
        resp = call(c.search_activities, start=page * 100, limit=100, start_date=start, end_date=end)
        batch = find_records(resp)
        found.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    recent = (end - timedelta(days=refresh_days)).isoformat()
    new = 0
    for item in found:
        aid = item.get("activityId")
        if not aid:
            continue
        path = ACT / f"{aid}.json"
        day = (item.get("startTimeLocal") or "")[:10]
        # Las de los últimos días se vuelven a pedir: puede que marcaras la sensación más tarde.
        if path.exists() and day < recent:
            continue
        detail = call(c.get_activity, aid)
        path.write_text(json.dumps({"list_item": item, "detail": detail}, ensure_ascii=False, indent=1, sort_keys=True))
        new += 1
    print(f"activities: {len(found)} en el rango, {new} descargadas/actualizadas")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14, help="días hacia atrás (por defecto 14)")
    args = ap.parse_args()

    key = os.environ.get("GARMIN_PERSONAL_API_KEY", "").strip()
    if not key:
        sys.exit("Falta GARMIN_PERSONAL_API_KEY (añádela como Secret del repo).")

    end = date.today()
    start = end - timedelta(days=args.days - 1)
    print(f"Sincronizando {start} → {end}")

    cache = Path(os.environ.get("RUNNER_TEMP", tempfile.gettempdir())) / "garmin-token.json"
    with PersonalApiAuthenticator(bearer_token_cache_file=cache) as auth:
        token = auth.obtain_token(key)
    with GarminPersonalApiClient(token.access_token) as c:
        zones = call(c.get_heart_rate_zones)
        if zones is not None:
            (RAW / "heart_rate_zones.json").parent.mkdir(parents=True, exist_ok=True)
            (RAW / "heart_rate_zones.json").write_text(json.dumps(zones, ensure_ascii=False, indent=1))
        sync_activities(c, start, end)  # lo más importante, primero
        sync_ranges(c, start, end)
        sync_sleep_detail(c, start, end)


if __name__ == "__main__":
    main()
