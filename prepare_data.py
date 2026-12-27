"""Reduce the raw NOAA downloads to the two small daily files in data/.

Usage: python prepare_data.py <folder with the raw files>

The raw files are large, so they are not in this repo. They are:
  NOAA51000_BuoyDataUpdated.csv, NOAA51001_BuoyDataUpdated.csv
      standard meteorological data from https://www.ndbc.noaa.gov/ (WVHT in meters, UTC)
  daily-summaries-*.csv
      NOAA GHCN-Daily, station USC00420072 (Alta, Utah), snowfall in inches
"""
import sys
from pathlib import Path

import pandas as pd

FEET = 3.28084
START, END = "2022-10-01", "2026-05-31"
OUT = Path(__file__).parent / "data"


def buoy_daily_max(path):
    raw = pd.read_csv(path, usecols=["datetime", "WVHT"], low_memory=False)
    height = pd.to_numeric(raw["WVHT"], errors="coerce")
    height.index = pd.to_datetime(raw["datetime"])
    height = height[height < 90]  # 99.00 means missing
    return (height.resample("D").max() * FEET).round(2)


def main(folder):
    folder = Path(folder)
    days = pd.date_range(START, END, name="date")

    buoys = pd.DataFrame(
        {f"buoy_{n}_max_ft": buoy_daily_max(folder / f"NOAA{n}_BuoyDataUpdated.csv")
         for n in (51000, 51001)}).reindex(days)
    buoys.to_csv(OUT / "buoy_daily.csv", index_label="date")

    snow_file, = folder.glob("daily-summaries-*.csv")
    snow = pd.read_csv(snow_file)
    snow = snow[snow["STATION"] == "USC00420072"]
    inches = pd.to_numeric(snow["SNOW"], errors="coerce")
    inches.index = pd.to_datetime(snow["DATE"], format="%m/%d/%Y")
    # Missing days stay blank. A missing day is not a zero.
    inches.reindex(days).rename("snow_in").to_csv(OUT / "alta_snowfall_daily.csv", index_label="date")


if __name__ == "__main__":
    main(sys.argv[1])
