# Contributing

- Found a wrong value? Open an issue with the city, month, hour and what you compared it with.
- New city: add it to `data/cities.json`, run `python scripts/build.py fetch` then `compute`.
- Run `python -m unittest discover -s tests` before a pull request.
- Do not edit the CSV files by hand. Do not commit raw downloads.
