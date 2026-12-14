# india-pet-heat-data

[![CI](https://github.com/sunderbharathi/india-pet-heat-data/actions/workflows/ci.yml/badge.svg)](https://github.com/sunderbharathi/india-pet-heat-data/actions/workflows/ci.yml)

How hot it feels in 25 Indian cities, hour by hour and month by month (2001-2025), for planning dog walks and other time outdoors.

## Demo: Chennai in May

| Hour (IST) | Typical day feels like | Hot day feels like |
|---|---|---|
| 06:00 | 32.6 C | 35.0 C |
| 09:00 | 37.4 C | 39.7 C |
| 12:00 | 40.3 C | 42.8 C |
| 15:00 | 40.0 C | 42.5 C |
| 18:00 | 37.3 C | 40.0 C |
| 21:00 | 35.8 C | 38.3 C |

## Files

| File | Rows | Columns |
|---|---|---|
| `data/hourly.csv` | 7,200 (25 cities x 12 months x 24 hours) | `feels_p50`, `feels_p90`, `air_p50` (C), `rh_p50` (%), `band_p50`, `band_p90`, `n` (days used) |
| `data/monthly.csv` | 300 | daily high and low, highest feels-like, hottest and coolest hour, rain |
| `data/cities.json` | 25 | name, region, latitude, longitude |

`p50` is a typical day, `p90` a hot day (only 1 day in 10 is hotter). Bands for people: 1 below heat-index range (under 26.7 C), 2 caution, 3 extreme caution (from 32.2 C), 4 danger (from 39.4 C), 5 extreme danger (from 51.7 C).

## Method and source

- Source: [NASA POWER](https://power.larc.nasa.gov/) hourly air temperature and humidity and daily rain (MERRA-2), API v2.10.5, fetched on 2026-11-30 and 2026-12-01.
- Feels-like value: the [US National Weather Service heat index](https://www.wpc.ncep.noaa.gov/html/heatindex_equation.shtml).
- Rebuild: `python scripts/build.py fetch` then `python scripts/build.py compute` (Python 3.10+, no packages).

## Limits

- This is **planning data, not veterinary advice**. There is no published heat-index limit for dogs; the bands are a human scale.
- MERRA-2 is a modelled grid of roughly 50 km, not a weather station. Streets, pavements and city heat islands can be much hotter.
- Past averages do not tell you today's weather. Check a current forecast.

## Licence and credit

Data: CC BY 4.0 (`LICENSE-DATA`). Code: MIT (`LICENSE`). Derived from data obtained from the NASA Langley Research Center POWER Project. NASA does not endorse this project.
