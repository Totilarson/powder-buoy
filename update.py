"""Bring the current ski season up to date from NOAA. A GitHub Action runs this every day.

Usage: python update.py

Adds new days to data/season_<season>.csv and writes data/current.js for the page.
The live buoy feed only goes back about 45 days, so older days are kept from earlier runs.
If any older days are missing, they are filled from NOAA's monthly or yearly archive.
The four finished seasons in analyze.py are not touched.
"""
import gzip
import json
from io import StringIO
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pandas as pd

from analyze import POP_GAP_DAYS, WINDOW, day, find_cycles, find_pops

DATA = Path(__file__).parent / "data"
FEET = 3.28084
BUOY_URL = "https://www.ndbc.noaa.gov/data/realtime2/{}.txt"
ARCHIVE_URL = "https://www.ndbc.noaa.gov/data/"
SNOW_URL = ("https://www.ncei.noaa.gov/access/services/data/v1?dataset=daily-summaries"
            "&stations=USC00420072&dataTypes=SNOW&units=standard&format=csv&startDate={}&endDate={}")


def download(url):
    with urlopen(Request(url, headers={"User-Agent": "powder-buoy"}), timeout=60) as reply:
        data = reply.read()
    return (gzip.decompress(data) if url.endswith(".gz") else data).decode("utf-8")


def daily_max(text):
    """Highest wave of each UTC day, in feet, from an NDBC standard meteorological file."""
    raw = pd.read_csv(StringIO(text), sep=r"\s+", skiprows=[1], na_values="MM")
    height = pd.to_numeric(raw["WVHT"], errors="coerce")
    height.index = pd.to_datetime(dict(year=raw["#YY"], month=raw["MM"], day=raw["DD"]))
    return (height[height < 90].groupby(level=0).max() * FEET).round(2)  # 99.00 means missing


def fetch_buoy(station):
    """The live feed, about the last 45 days."""
    return daily_max(download(BUOY_URL.format(station)))


def fetch_archive(station, month):
    """One past month. NOAA moves it from a plain file to a monthly file to a yearly file."""
    folder = f"stdmet/{month:%b}/{station}"
    for name in (f"{folder}{month.month:x}{month.year}.txt.gz", f"{folder}.txt",
                 f"historical/stdmet/{station}h{month.year}.txt.gz"):
        try:
            found = daily_max(download(ARCHIVE_URL + name))
        except HTTPError as error:
            if error.code == 404:
                continue
            raise
        found = found[found.index.to_period("M") == month]
        if len(found):
            return found
    return pd.Series(dtype=float)  # not posted yet


def fill_from_archive(waves, station, live_start):
    """Fill days that are missing from before the live feed starts."""
    missing = waves[:live_start - day(1)]
    missing = missing.index[missing.isna()]
    for month in missing.to_period("M").unique():
        found = fetch_archive(station, month).reindex(waves.index)
        waves = pd.concat([waves, found], axis=1).max(axis=1)
        print(f"{station}: looked in the {month} archive, {waves[missing].isna().sum()} older days still missing")
    return waves


def fetch_snow(start, end):
    """Daily snowfall at Alta, in inches."""
    raw = pd.read_csv(StringIO(download(SNOW_URL.format(start.date(), end.date()))), parse_dates=["DATE"])
    return pd.to_numeric(raw.set_index("DATE")["SNOW"], errors="coerce").dropna()


def pop_result(pop, starts, snow, season_end):
    """yes, no, wait (snowfall not reported yet) or unknown (snowfall missing)."""
    first, last = pop + day(WINDOW[0]), pop + day(WINDOW[1])
    if any(first <= s <= last for s in starts):
        return "yes"
    needed = snow[first:min(last + day(2), season_end)]  # a cycle takes 3 days to show
    if needed.notna().all():
        return "no"
    reported = snow.last_valid_index()
    return "wait" if reported is None or reported < needed.index[-1] else "unknown"


def main(today=None):
    today = today or pd.Timestamp.now("UTC").tz_localize(None).normalize()
    year = today.year if today >= pd.Timestamp(today.year, 11, 25) else today.year - 1
    name = f"{year}-{(year + 1) % 100}"
    start, end = pd.Timestamp(year, 11, 25), pd.Timestamp(year + 1, 4, 20)
    days = pd.date_range(start, end, name="date")

    path = DATA / f"season_{name}.csv"
    columns = ["buoy_51000_max_ft", "buoy_51001_max_ft", "snow_in"]
    table = pd.read_csv(path, index_col="date", parse_dates=True) if path.exists() else pd.DataFrame(columns=columns)
    table = table.reindex(days).astype(float)

    sources = {"buoy_51000_max_ft": lambda: fetch_buoy(51000), "buoy_51001_max_ft": lambda: fetch_buoy(51001),
               "snow_in": lambda: fetch_snow(start, min(today, end))}
    failed, live_start = 0, {}
    for column, fetch in sources.items():
        try:
            new = fetch()
            live_start[column] = new.index.min()
            new = new.reindex(days)
        except Exception as error:  # keep the saved data if one source is down
            print(f"::warning::{column} was not updated: {error}")
            failed += 1
            continue
        if column == "snow_in":
            table[column] = new.fillna(table[column])  # NOAA revises recent snowfall
        else:
            table[column] = pd.concat([table[column], new], axis=1).max(axis=1)  # the oldest day in the feed is partial
    for station in (51000, 51001):
        column = f"buoy_{station}_max_ft"
        try:
            table[column] = fill_from_archive(table[column], station, live_start.get(column, today - day(44)))
        except Exception as error:
            print(f"::warning::{column} archive was not checked: {error}")
    if failed == len(sources):
        raise SystemExit("No NOAA source could be reached. Nothing was changed.")
    table.to_csv(path)

    season = {name: (start, end)}
    snow, waves = table["snow_in"], table[columns[:2]].max(axis=1)
    pops, cycles = find_pops(waves, POP_GAP_DAYS, season), find_cycles(snow, season)
    starts = [c[0] for c in cycles]
    iso = lambda d: None if d is None else d.strftime("%Y-%m-%d")
    clean = lambda s: [None if pd.isna(v) else round(float(v), 1) for v in s]
    reported = snow.last_valid_index()
    current = {
        "season": name, "wavesThrough": iso(waves.last_valid_index()), "snowThrough": iso(reported),
        "snowMissing": [iso(d) for d in snow[:reported].index[snow[:reported].isna()]] if reported is not None else [],
        "pops": [{"season": name, "date": iso(p["date"]), "ft": round(p["ft"], 1),
                  "result": pop_result(p["date"], starts, snow, end),
                  "from": iso(p["date"] + day(WINDOW[0])), "to": iso(p["date"] + day(WINDOW[1])),
                  "started": [iso(s) for s in starts if WINDOW[0] <= (s - p["date"]).days <= WINDOW[1]]}
                 for p in pops],
        "data": {"start": iso(start), "b51000": clean(table[columns[0]]), "b51001": clean(table[columns[1]]),
                 "snow": clean(snow), "cycles": [[iso(a), iso(b)] for a, b in cycles]},
    }
    (DATA / "current.js").write_text("const CURRENT = " + json.dumps(current, separators=(",", ":")) + ";\n", encoding="utf-8")
    print({k: v for k, v in current.items() if k != "data"}, current["data"]["cycles"])


if __name__ == "__main__":
    main()
