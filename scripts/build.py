#!/usr/bin/env python3
"""Fetch NASA POWER data and build the hourly heat tables for Indian cities.

  python scripts/build.py fetch     download into raw/ (git-ignored; existing files are kept)
  python scripts/build.py compute   write data/*.csv from raw/

Heat index: US National Weather Service procedure
(https://www.wpc.ncep.noaa.gov/html/heatindex_equation.shtml). Below 80 F (26.7 C) the
"feels-like" value is the air temperature. India Standard Time is UTC+5:30, so IST hh:00 is
the mean of UTC (hh-6):00 and (hh-5):00. p50 = typical day, p90 = hot day, 2001-2025.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import json
import math
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "raw"
DATA = ROOT / "data"
YEAR_START, YEAR_END = 2001, 2025
CHUNK_YEARS = 5
HOURLY_URL = ("https://power.larc.nasa.gov/api/temporal/hourly/point?parameters=T2M,RH2M"
              "&community=RE&longitude={lon}&latitude={lat}&start={start}&end={end}"
              "&format=JSON&time-standard=UTC")
DAILY_URL = ("https://power.larc.nasa.gov/api/temporal/daily/point?parameters=PRECTOTCORR"
             "&community=AG&longitude={lon}&latitude={lat}&start={start}&end={end}&format=JSON")

CITIES = json.loads((DATA / "cities.json").read_text(encoding="utf-8"))

FILL = -999.0
BANDS = [  # (code, lower bound C inclusive, label): NWS heat-index categories for people
    (1, -100.0, "Below heat-index range"),
    (2, 26.7, "Caution"),
    (3, 32.2, "Extreme caution"),
    (4, 39.4, "Danger"),
    (5, 51.7, "Extreme danger"),
]
WALK_MAX_BAND = 2  # a "cooler walk window" hour is band 1 or 2 (feels-like below 32.2 C)


def f_to_c(f: float) -> float:
    return (f - 32.0) * 5.0 / 9.0


def c_to_f(c: float) -> float:
    return c * 9.0 / 5.0 + 32.0


def heat_index_c(t_c: float, rh: float) -> float:
    """NWS heat index (WPC procedure). Returns feels-like in C; air temp when HI < 80 F."""
    t = c_to_f(t_c)
    simple = 0.5 * (t + 61.0 + ((t - 68.0) * 1.2) + (rh * 0.094))
    if (simple + t) / 2.0 < 80.0:
        return t_c  # outside the heat-index range: report air temperature
    hi = (-42.379 + 2.04901523 * t + 10.14333127 * rh - 0.22475541 * t * rh
          - 0.00683783 * t * t - 0.05481717 * rh * rh + 0.00122874 * t * t * rh
          + 0.00085282 * t * rh * rh - 0.00000199 * t * t * rh * rh)
    if rh < 13.0 and 80.0 <= t <= 112.0:
        hi -= ((13.0 - rh) / 4.0) * math.sqrt((17.0 - abs(t - 95.0)) / 17.0)
    elif rh > 85.0 and 80.0 <= t <= 87.0:
        hi += ((rh - 85.0) / 10.0) * ((87.0 - t) / 5.0)
    return f_to_c(hi)


def band_of(feels_c: float) -> int:
    code = 1
    for c, lo, _ in BANDS:
        if feels_c >= lo:
            code = c
    return code


def pctl(values: list[float], q: float) -> float:
    """Linear-interpolated percentile (same as numpy's default), q in 0..100."""
    s = sorted(values)
    if not s:
        return float("nan")
    k = (len(s) - 1) * q / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


# ---------------------------------------------------------------- fetch
def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "india-pet-heat-data/1.0"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read()
        except Exception as e:  # network blips: retry with backoff
            if attempt == 3:
                raise
            print(f"  retry {attempt + 1} after error: {e}", file=sys.stderr)
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def fetch(run_dir: Path) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for c in CITIES:
        jobs = []
        for y0 in range(YEAR_START, YEAR_END + 1, CHUNK_YEARS):
            y1 = min(y0 + CHUNK_YEARS - 1, YEAR_END)
            jobs.append((f"{c['slug']}-hourly-{y0}-{y1}.json.gz",
                         HOURLY_URL.format(lat=c["lat"], lon=c["lon"], start=f"{y0}0101", end=f"{y1}1231")))
        jobs.append((f"{c['slug']}-daily-{YEAR_START}-{YEAR_END}.json.gz",
                     DAILY_URL.format(lat=c["lat"], lon=c["lon"], start=f"{YEAR_START}0101", end=f"{YEAR_END}1231")))
        for name, url in jobs:
            p = run_dir / name
            if p.exists():
                print(f"exists, not overwriting: {p.name}")
            else:
                body = get(url)
                d = json.loads(body)
                if "properties" not in d:
                    raise SystemExit(f"API error for {name}: {d.get('messages')}")
                with gzip.open(p, "wb") as fh:
                    fh.write(body)
                print(f"saved {p.name} ({len(body):,} bytes)")
                time.sleep(1.0)  # be polite to a free public service
            manifest.append({"file": name, "url": url,
                             "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
    (run_dir / "MANIFEST.json").write_text(json.dumps(
        {"fetched": dt.date.today().isoformat(), "source": "NASA POWER", "files": manifest}, indent=1))


# ---------------------------------------------------------------- compute
def load(run_dir: Path, name: str) -> dict:
    with gzip.open(run_dir / name, "rb") as fh:
        return json.loads(fh.read())


def compute_city(run_dir: Path, c: dict) -> dict:
    t_utc: dict[dt.datetime, float] = {}
    rh_utc: dict[dt.datetime, float] = {}
    api_version = None
    elevation = None
    for y0 in range(YEAR_START, YEAR_END + 1, CHUNK_YEARS):
        y1 = min(y0 + CHUNK_YEARS - 1, YEAR_END)
        d = load(run_dir, f"{c['slug']}-hourly-{y0}-{y1}.json.gz")
        api_version = d["header"]["api"]["version"]
        elevation = d["geometry"]["coordinates"][2]
        assert d["header"]["time_standard"] == "UTC"
        for k, v in d["properties"]["parameter"]["T2M"].items():
            ts = dt.datetime.strptime(k, "%Y%m%d%H")
            if v != FILL:
                t_utc[ts] = v
        for k, v in d["properties"]["parameter"]["RH2M"].items():
            ts = dt.datetime.strptime(k, "%Y%m%d%H")
            if v != FILL:
                rh_utc[ts] = v

    expected_hours = int((dt.datetime(YEAR_END + 1, 1, 1) - dt.datetime(YEAR_START, 1, 1)).total_seconds() // 3600)
    missing_t = expected_hours - len(t_utc)
    missing_rh = expected_hours - len(rh_utc)

    # IST whole-hour series: IST hh:00 == UTC (hh-5):30 -> mean of UTC (hh-6):00 and (hh-5):00
    feels: dict[tuple[int, int], list[float]] = {}   # (month, hour) -> feels-like values
    air: dict[tuple[int, int], list[float]] = {}
    rhs: dict[tuple[int, int], list[float]] = {}
    day_max: dict[dt.date, float] = {}
    day_min: dict[dt.date, float] = {}
    day_hi_max: dict[dt.date, float] = {}
    day_count: dict[dt.date, int] = {}
    start = dt.datetime(YEAR_START, 1, 1, 0)
    end = dt.datetime(YEAR_END + 1, 1, 1, 0)
    ist = start
    one_h = dt.timedelta(hours=1)
    while ist < end:
        u_a = ist - dt.timedelta(hours=6)
        u_b = ist - dt.timedelta(hours=5)
        if u_a in t_utc and u_b in t_utc and u_a in rh_utc and u_b in rh_utc:
            t = (t_utc[u_a] + t_utc[u_b]) / 2.0
            rh = (rh_utc[u_a] + rh_utc[u_b]) / 2.0
            hi = heat_index_c(t, rh)
            key = (ist.month, ist.hour)
            feels.setdefault(key, []).append(hi)
            air.setdefault(key, []).append(t)
            rhs.setdefault(key, []).append(rh)
            day = ist.date()
            day_max[day] = max(day_max.get(day, -99.0), t)
            day_min[day] = min(day_min.get(day, 99.0), t)
            day_hi_max[day] = max(day_hi_max.get(day, -99.0), hi)
            day_count[day] = day_count.get(day, 0) + 1
        ist += one_h
    # only complete IST days count for daily max/min (the first IST day lacks its first 6 hours)
    full_days = [d for d, n in day_count.items() if n == 24]

    daily = load(run_dir, f"{c['slug']}-daily-{YEAR_START}-{YEAR_END}.json.gz")
    rain = {dt.datetime.strptime(k, "%Y%m%d").date(): v
            for k, v in daily["properties"]["parameter"]["PRECTOTCORR"].items() if v != FILL}
    n_years = YEAR_END - YEAR_START + 1

    months = []
    for m in range(1, 13):
        dmax = [day_max[d] for d in full_days if d.month == m]
        dmin = [day_min[d] for d in full_days if d.month == m]
        dhim = [day_hi_max[d] for d in full_days if d.month == m]
        hours = []
        for h in range(24):
            fv = feels[(m, h)]
            p50, p90 = pctl(fv, 50), pctl(fv, 90)
            hours.append({
                "h": h,
                "feels_p50": round(p50, 1), "feels_p90": round(p90, 1),
                "air_p50": round(pctl(air[(m, h)], 50), 1),
                "rh_p50": round(pctl(rhs[(m, h)], 50)),
                "band_p50": band_of(p50), "band_p90": band_of(p90),
                "n": len(fv),
            })
        mrain = [v for d, v in rain.items() if d.month == m]
        rain_total_mean = sum(mrain) / n_years
        rainy_days_mean = sum(1 for v in mrain if v >= 2.5) / n_years
        hottest = max(hours, key=lambda x: x["feels_p50"])
        coolest = min(hours, key=lambda x: x["feels_p50"])
        months.append({
            "m": m,
            "high_p50": round(pctl(dmax, 50), 1),
            "high_p90": round(pctl(dmax, 90), 1),
            "low_p50": round(pctl(dmin, 50), 1),
            "feels_max_p50": round(pctl(dhim, 50), 1),
            "feels_max_p90": round(pctl(dhim, 90), 1),
            "hottest_hour": hottest["h"], "hottest_feels_p50": hottest["feels_p50"],
            "coolest_hour": coolest["h"], "coolest_feels_p50": coolest["feels_p50"],
            "walk_hours_p50": [x["h"] for x in hours if x["band_p50"] <= WALK_MAX_BAND],
            "walk_hours_p90": [x["h"] for x in hours if x["band_p90"] <= WALK_MAX_BAND],
            "rain_mm_mean": round(rain_total_mean),
            "rainy_days_mean": round(rainy_days_mean, 1),
            "days": len(dmax),
            "hours": hours,
        })
    return {
        **c,
        "grid_elevation_m": elevation,
        "api_version": api_version,
        "missing_hours_t2m": missing_t,
        "missing_hours_rh2m": missing_rh,
        "ist_hours_used": sum(len(v) for v in feels.values()),
        "months": months,
    }


def compute(run_dir: Path) -> None:
    hourly, monthly = [], []
    for c in CITIES:
        print(f"computing {c['name']} ...")
        r = compute_city(run_dir, c)
        for m in r["months"]:
            monthly.append({"city": c["slug"], "month": m["m"], **{k: m[k] for k in MONTHLY[2:]}})
            for h in m["hours"]:
                hourly.append({"city": c["slug"], "month": m["m"], "hour_ist": h["h"], **{k: h[k] for k in HOURLY[3:]}})
    for name, fields, rows in (("hourly.csv", HOURLY, hourly), ("monthly.csv", MONTHLY, monthly)):
        with open(DATA / name, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fields, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        print(f"wrote data/{name}: {len(rows)} rows")


HOURLY = ["city", "month", "hour_ist", "feels_p50", "feels_p90", "air_p50", "rh_p50", "band_p50", "band_p90", "n"]
MONTHLY = ["city", "month", "high_p50", "high_p90", "low_p50", "feels_max_p50", "feels_max_p90",
           "hottest_hour", "coolest_hour", "rain_mm_mean", "rainy_days_mean", "days"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=["fetch", "compute"])
    ap.add_argument("--raw", type=Path, default=RAW)
    a = ap.parse_args()
    if a.stage == "fetch":
        fetch(a.raw)
    else:
        compute(a.raw)


if __name__ == "__main__":
    main()
