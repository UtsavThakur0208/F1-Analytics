# Formula 1 Performance Analytics

A Streamlit dashboard for comparing drivers, teams, grid-to-finish movement and pit-stop performance. This data snapshot contains 26,759 result rows for 1,125 Grand Prix across the 1950–2024 seasons; it does not pull live telemetry.

## Start here

```bash
python -m venv .venv
# Activate .venv using your shell, then:
python -m pip install -r requirements.txt
python -m streamlit run DashBoard/streamlit_app.py
```

The app uses the committed CSVs, so you do not need to run the notebooks first. Open **Driver Comparison** and set the year slider to a single season to compare two drivers under the same points system. The constructor selector affects only the team points trend.

## What the numbers mean

- **Grid-to-finish:** recorded grid position minus official classified finish. Only running finishes with positive grid positions are included. This is net movement, not an overtake count.
- **DNF rate:** non-finishes divided by recorded starters with a known status. Running finishes include drivers marked one or more laps down. Pre-race exclusions, disqualifications and ambiguous non-start statuses are omitted. Historical classifications can be incomplete.
- **Driver Performance Index:** `0.4 × win % + 0.3 × podium % + 0.2 × points/start − 0.1 × DNF %`. The ranking requires at least 10 starts in the selected period. DPI does not adjust for team strength or changes in points rules.
- **Pit stops:** reported pit-stop durations are not necessarily stationary tire-change times. The stop-count chart shows association with finishing position, not a causal effect.

## Repository map

- [Dashboard entry point](DashBoard/streamlit_app.py)
- [Source data](Data/Raw) and [processed tables](Data/Processed)
- [Cleaning, feature engineering and EDA notebooks](NoteBooks)
- [Static chart previews](Images)

Source: bundled Ergast Formula 1 historical data. Built by Utsav Thakur.
