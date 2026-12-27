"""Test the Powder Buoy legend. Reads data/*.csv, writes data/results.js and chart.png.

Usage: python analyze.py
"""
import json
from math import comb
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).parent
POP_FT = 20            # daily maximum wave height at either buoy
POP_GAP_DAYS = 3       # pop days this close together count as one pop
CYCLE_IN = 12          # inches over 3 consecutive days
WINDOW = (10, 18)      # days after the pop
TRIP_STARTS = range(9, 15)   # 5-day trips on days 9-13 through 14-18
YEARS = range(2022, 2026)
SEASONS = {f"{y}-{(y + 1) % 100}": (pd.Timestamp(y, 11, 25), pd.Timestamp(y + 1, 4, 20)) for y in YEARS}


def day(n):
    return pd.Timedelta(days=n)


def find_pops(waves, gap, seasons=SEASONS):
    """First day of each group of days at or above POP_FT, with the group's highest wave."""
    pops = []
    for name, (start, end) in seasons.items():
        last = None
        for date, height in waves[start:end].items():
            if not height >= POP_FT:
                continue
            if last is not None and (date - last).days <= gap:
                pops[-1]["ft"] = max(pops[-1]["ft"], height)
            else:
                pops.append({"season": name, "date": date, "ft": height})
            last = date
    return pops


def find_cycles(snow, seasons=SEASONS):
    """Runs of overlapping 3-day periods totaling CYCLE_IN or more, as (first day, last day)."""
    total = snow.rolling(3).sum().shift(-2)  # blank if any of the 3 days is missing
    cycles = []
    for start, end in seasons.values():
        season_first = len(cycles)
        for date in pd.date_range(start, end - day(2)):
            if not total[date] >= CYCLE_IN:
                continue
            if len(cycles) > season_first and date <= cycles[-1][1]:
                cycles[-1][1] = date + day(2)
            else:
                cycles.append([date, date + day(2)])
    return cycles


def main():
    buoys = pd.read_csv(HERE / "data/buoy_daily.csv", index_col="date", parse_dates=True)
    snow = pd.read_csv(HERE / "data/alta_snowfall_daily.csv", index_col="date", parse_dates=True)["snow_in"]
    waves = buoys.max(axis=1)
    pops, cycles = find_pops(waves, POP_GAP_DAYS), find_cycles(snow)
    starts = {c[0] for c in cycles}

    def hit(date, first, last):
        return any(date + day(k) in starts for k in range(first, last + 1))

    def random_rate(length):
        """Share of all periods of this length, wholly inside a season, in which a cycle starts."""
        return float(np.mean([hit(d, 0, length - 1) for s, e in SEASONS.values()
                              for d in pd.date_range(s, e - day(length - 1))]))

    n = len(pops)
    hits = sum(hit(p["date"], *WINDOW) for p in pops)
    base = random_rate(WINDOW[1] - WINDOW[0] + 1)
    luck = sum(comb(n, k) * base**k * (1 - base)**(n - k) for k in range(hits, n + 1))

    # The slider: a cycle starts within 4 days either side of the shifted pop. 14 days = days 10-18.
    lags = [sum(hit(p["date"], k - 4, k + 4) for p in pops) for k in range(31)]

    # 5-day trips, and how often random days do as well when they also get to pick the best trip
    trips = {k: sum(hit(p["date"], k, k + 4) for p in pops) for k in TRIP_STARTS}
    table = np.array([[hit(d, k, k + 4) for k in TRIP_STARTS] for s, e in SEASONS.values()
                      for d in pd.date_range(s, e - day(WINDOW[1]))])
    picks = np.random.default_rng(0).integers(len(table), size=(20000, n))
    best_luck = float((table[picks].sum(axis=1).max(axis=1) >= max(trips.values())).mean())

    wide = find_pops(waves, 5)
    iso = lambda d: d.strftime("%Y-%m-%d")
    clean = lambda s: [None if pd.isna(v) else round(float(v), 1) for v in s]
    results = {
        "pops": [{"season": p["season"], "date": iso(p["date"]), "ft": round(p["ft"], 1),
                  "hit": hit(p["date"], *WINDOW),
                  "after": [(c[0] - p["date"]).days for c in cycles if 0 <= (c[0] - p["date"]).days <= 30]}
                 for p in pops],
        "hits": hits, "base": round(base, 4), "luck": round(luck, 4), "lags": lags,
        "trips": trips, "tripBase": round(random_rate(5), 4), "tripBestLuck": round(best_luck, 4),
        "wide": {"n": len(wide), "hits": sum(hit(p["date"], *WINDOW) for p in wide)},
        "missing": {"buoy": sum(int(waves[s:e].isna().sum()) for s, e in SEASONS.values()),
                    "snow": [iso(d) for s, e in SEASONS.values() for d in snow[s:e].index[snow[s:e].isna()]]},
        "seasons": {name: {"start": iso(s), "b51000": clean(buoys["buoy_51000_max_ft"][s:e]),
                           "b51001": clean(buoys["buoy_51001_max_ft"][s:e]), "snow": clean(snow[s:e]),
                           "cycles": [[iso(a), iso(b)] for a, b in cycles if s <= a <= e]}
                    for name, (s, e) in SEASONS.items()},
    }
    (HERE / "data/results.js").write_text("const RESULTS = " + json.dumps(results, separators=(",", ":")) + ";\n",
                                          encoding="utf-8")
    print(json.dumps({k: v for k, v in results.items() if k not in ("seasons", "pops")}, indent=1))
    for p in results["pops"]:
        print(p)
    draw_chart(waves, snow, pops, cycles, hit)


def draw_chart(waves, snow, pops, cycles, hit, name="2025-26"):
    """One still image, 1300 px wide, of the most recent season."""
    start, end = SEASONS[name]
    plt.rcParams.update({"font.family": ["Arial", "DejaVu Sans"], "font.size": 11})
    fig, (top, low) = plt.subplots(2, 1, sharex=True, figsize=(13, 6.6), dpi=100)
    top.plot(waves[start:end], color="#257de0", lw=2)
    top.axhline(POP_FT, color="#666666", lw=1, ls="--")
    top.text(end, POP_FT + .4, "20 ft", ha="right", color="#666666")
    for p in (p for p in pops if p["season"] == name):
        peak = waves[p["date"]]
        top.plot(p["date"], peak, "o", ms=9, mec="#191919", mfc="#191919" if hit(p["date"], *WINDOW) else "white")
        top.annotate(f"{p['date']:%b} {p['date'].day}", (p["date"], peak), (-9, 3), textcoords="offset points", ha="right")
    top.set_ylim(0, 30)
    top.set_title("Highest wave of the day, buoys 51000 and 51001 (ft)", loc="left", fontsize=12)
    s = snow[start:end]
    in_cycle = [any(a <= d <= b for a, b in cycles) for d in s.index]
    low.bar(s.index, s, width=.8, color=["#191919" if c else "#a8a8a8" for c in in_cycle])
    low.set_ylim(0, 35)
    low.set_title("Snowfall at Alta (in). Black days are part of a powder cycle.", loc="left", fontsize=12)
    low.xaxis.set_major_locator(mdates.MonthLocator())
    low.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    low.set_xlim(start - day(1), end + day(1))
    for ax in (top, low):
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e7e7e7")
        ax.set_axisbelow(True)
    fig.text(.01, .01, "Filled circle: a powder cycle started 10 to 18 days later. Open circle: none did. Data: NOAA.",
             color="#666666", fontsize=10)
    fig.tight_layout(rect=(0, .035, 1, 1))
    fig.savefig(HERE / "chart.png")


if __name__ == "__main__":
    main()
