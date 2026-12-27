# Powder Buoy

A test of a ski legend: when a NOAA buoy near Hawaii "pops", Alta, Utah gets a powder day about two weeks later.

Page: https://totilarson.github.io/powder-buoy/

The legend belongs to Mike Ruzek's [Powder Buoy](https://powderbuoy.com/). This project is not connected to that site.

## Files

- `index.html`: the page
- `PowderBuoy.ipynb`: the analysis step by step, a good place to start
- `analyze.py`: finds the pops and powder cycles, works out the hit rates, and writes `data/results.js` and `chart.png`
- `prepare_data.py`: reduces the raw NOAA downloads to the daily files in `data/`
- `data/buoy_daily.csv`: highest wave of each UTC day at buoys 51000 and 51001, in feet
- `data/alta_snowfall_daily.csv`: daily snowfall at Alta, in inches. Blank means missing.
- `data/results.js`: the results the page loads
- `update.py`: gets the current season from NOAA and writes `data/season_<season>.csv` and `data/current.js`
- `.github/workflows/update.yml`: runs `update.py` every day and publishes the page

## Run it

    pip install pandas matplotlib
    python analyze.py

Then open `index.html` in a browser. The definitions are at the top of `analyze.py`.

The four finished seasons are the test. The current season is shown on the page but is not part of the results until it is over.

## Data

- Waves: [NOAA National Data Buoy Center](https://www.ndbc.noaa.gov/)
- Snowfall: Menne, M.J., I. Durre, B. Korzeniewski, S. McNeal, K. Thomas, X. Yin, S. Anthony, R. Ray, R.S. Vose, B.E. Gleason, and T.G. Houston (2012): Global Historical Climatology Network - Daily (GHCN-Daily), Version 3. Station USC00420072, 2022-2026. NOAA National Climatic Data Center. https://doi.org/10.7289/V5D21VHZ. Accessed July 10, 2026.

The daily files are derived from NOAA data. NOAA does not endorse this project.

## License

The code is under the [MIT License](LICENSE). You are welcome to use it and change it.
