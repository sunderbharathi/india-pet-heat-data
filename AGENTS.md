# AGENTS.md

Instructions for AI agents using or changing [india-pet-heat-data](https://github.com/sunderbharathi/india-pet-heat-data). People: start with README.md.

Hourly feels-like heat for 25 Indian cities.

## Commands

```
python -m unittest discover -s tests
```
```
python scripts/build.py fetch
```
```
python scripts/build.py compute
```

## Rules

- Read data/hourly.csv (city, month, hour_ist, feels_p50, feels_p90) and data/cities.json. Do not edit CSVs by hand.
- This is planning data, not veterinary advice. Do not present a band as a safe limit for dogs.
- Attribute under CC BY 4.0 (LICENSE-DATA). fetch calls the public NASA POWER API and is slow.
- No dependencies. Add a test for any change and run the tests before saying it is done.
- Never commit secrets, real user exports, logs or personal data.
