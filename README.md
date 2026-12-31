# 🏎️ Formula 1 Performance Analytics Dashboard

Historical Grand Prix analytics using **Python, Pandas, NumPy, Plotly, Streamlit and Jupyter**. Explore wins, podium rates, GP points, retirement rates, net grid-to-finish change and recorded pit-lane durations. The dashboard is descriptive, not a prediction model or live telemetry feed.

## Data and scope

The checked-in `Data/Raw/` CSVs use the historical [Ergast F1 database](https://ergast.com/mrd/) format. The original download URL, revision and data licence are not recorded in the repository; verify attribution and redistribution permissions before publishing a new copy beyond this existing project. No external data API is required to build or analyze the local snapshot.

| Source | Grain and coverage |
|---|---|
| `results.csv` | 26,759 unique result records, 1,125 Grand Prix events, 1950–2024 |
| `races.csv`, `drivers.csv`, `constructors.csv` | Unique race, driver and constructor dimension keys |
| `status.csv` | Status ID → status description |
| `pit_stops.csv` | 11,371 recorded stops, 2011–2024, keyed by race/driver/stop |
| Other raw tables | Qualifying, sprint results, circuits, seasons, lap times and separate championship result/standing files are preserved but not used in these dashboard KPIs |

**Grand Prix points only:** the points charts, comparison cards and DPI do not include sprint points or championship deductions/adjustments. They are not official championship standings. Compare eras cautiously: calendars, points systems, rules, cars and team names vary.

## Repository structure

```text
F1-Analytics/
├── DashBoard/
│   ├── streamlit_app.py       # Five-tab Streamlit UI
│   ├── analytics.py           # Validation, joins, metrics, filters, aggregation
│   ├── pipeline.py            # Reproducible raw → processed tables
│   ├── __init__.py
│   └── streamlit              # Existing empty legacy file (unused)
├── Data/
│   ├── Raw/                   # Original CSV snapshot (unchanged)
│   └── Processed/
│       ├── processedmaster_df.csv
│       ├── processeddriver_season_stats.csv
│       ├── processedconstructor_season_stats.csv
│       ├── processedpit_agg.csv
│       └── processedpit_stops_clean.csv
├── Images/                    # Logo and legacy EDA figures
├── NoteBooks/
│   ├── 01_data_cleaning.ipynb
│   ├── 02_feature_engineering.ipynb
│   ├── 03_eda_drivers.ipynb
│   ├── 04_eda_constructors.ipynb
│   └── 05_pit_stop_analysis.ipynb
├── scripts/verify_notebooks.py
├── tests/
│   ├── test_analytics.py
│   └── test_dashboard.py
├── requirements.txt
├── requirements-dev.txt
└── AUDIT_REPORT.md
```

The original figures in `Images/` are retained as legacy artifacts, not current dashboard screenshots. No live deployment URL is asserted for this revision.

## Installation and local execution

Use Python 3.11 or 3.12 (tested with 3.12.16). The pinned runtime dependencies are unchanged from the repository's existing Streamlit environment.

From the repository root, on Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m DashBoard.pipeline
python -m streamlit run DashBoard/streamlit_app.py
```

On macOS/Linux:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m DashBoard.pipeline
python -m streamlit run DashBoard/streamlit_app.py
```

If Python 3.11 is installed instead, use `py -3.11` or `python3.11` to create the environment. Open the local URL printed by Streamlit (typically http://localhost:8501). Committed processed CSVs allow launching without regeneration; regenerate after input/metric changes and restart Streamlit to clear its cached data. Alternatively rebuild to a separate folder with `python -m DashBoard.pipeline --output path/to/folder`.

### Notebook workflow and tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python scripts/verify_notebooks.py
```

Open the notebooks in VS Code's Jupyter extension (select the same virtual environment) or a local Jupyter frontend, e.g. install JupyterLab separately with `python -m pip install jupyterlab` and run `jupyter lab`. Execute notebooks 01 → 05 from within this repository. Notebook 01 inspects source data; notebook 02 regenerates all five processed files. Notebooks 03–05 recreate the EDA figures using the shared definitions.

The verification script executes all notebook cells without writing notebook outputs. If the environment blocks Jupyter kernel sockets, run `python scripts/verify_notebooks.py --cells` to validate notebook schemas and execute cells in isolated IPython processes. This verifies computations/figure generation but not the Jupyter client/server transport.

## Pipeline and data quality

1. Treat `\N` as missing; parse required numeric fields and reject malformed values. A missing official finishing position is legitimate. Validate unique `resultId` and dimension IDs.
2. Left-join race, driver, constructor and status dimensions with many-to-one validation, reject unmatched keys, rename conflicting columns before merges.
3. Preserve the result-record grain. The snapshot has 91 additional records under the nonunique race/driver key, from historical multiple entries and shared drives. They are **not duplicate result IDs**. Do not arbitrarily remove them. Three GPs have two winning driver credit records; team GP wins count the race once.
4. Compute result flags and finish/grid metrics once in `analytics.py`. Aggregate driver and constructor seasons from the master, not rounded season averages.
5. Clean pit stops at race/driver/stop grain. Numeric duration = `milliseconds / 1000`. Keep every valid stop; aggregate once per race/driver and validate the matching result keys before one join. Missing stop counts mean no matched record, not zero stops. The pipeline rejects ambiguous pit keys rather than multiplying historical records.
6. Rebuild the full processed snapshot from raw; no processed file is re-joined to itself. The app reads the master and clean stop detail, then aggregates filtered result records on demand.

### KPI definitions

| Metric | Definition |
|---|---|
| Total races / unique drivers / constructors | Distinct source race, driver and constructor IDs represented in the selected results (including non-start entries). |
| Wins, podiums, top 10 | Numeric official `position` = 1, 1–3 or 1–10 respectively, among classified result records; top 10 is not necessarily a points finish. Constructor wins are distinct winning GPs; constructor podiums are distinct race/position podium slots. |
| Finish status | `Finished` or a `+N Lap(s)` status. This is a status-based proxy; a lapped status does not guarantee a classified finish or physical crossing of the line. |
| Classified result | Numeric positive official position, excluding explicit non-start/excluded/unclassified outcomes. A retirement may still be classified. |
| Inferred result-entry starts | Exclude “Did not qualify”, “Did not prequalify”, “107% Rule”, zero-lap withdrawals and sanctions with zero laps and no grid evidence; keep zero-lap accidents/retirements. A single historical driver may have multiple started result records per GP; these are not exact official start counts. |
| DNF (retirement) | A recognized retirement/cause status, including withdrawals after recorded laps and not-restarted records. Excludes explicit non-start, disqualification/exclusion/underweight, finish and ambiguous “Not classified” statuses. DNF rate = retirements ÷ inferred result-entry starts, for both drivers and constructors. An excluded starter remains in the denominator, not the DNF numerator. |
| Average finish | Arithmetic mean of official numeric position for finish-status classified records only; show number of eligible finishes. Do not average already-aggregated season means. |
| Net grid-to-finish change | Positive grid minus official classified position, only for finish-status classified records. Grid 0 (pit-lane/unknown/non-grid starts) and non-finishers excluded. Rank by mean over eligible observations and display sample counts. |
| GP result points | Sum of raw `results.csv` points, retaining shared/fractional points. Constructor totals are credited driver points, not official championship standings. |
| Recorded pit-lane duration | Individual stop duration from milliseconds. Timing comparison and distribution use >0 to ≤60 s and a stop-weighted arithmetic mean, with observation counts. This includes entry/exit traversal, not stationary crew service. Longer timed stops are retained in total recorded stop counts. |
| Stop strategy | Mean official finish among finish-status classified entries with 1–4 observed stops (all valid recorded durations count); no inference of causation or optimal strategy. |

### Driver Performance Index (DPI)

The single formula is implemented in `calculate_dpi` in `analytics.py`:

```text
DPI = 100 × (
    0.40 × win_rate
  + 0.30 × podium_rate
  + 0.20 × clip(points_per_start / 26, 0, 1)
  + 0.10 × (1 - retirement_rate)
)
```

The rates are fractions of inferred result-entry starts. The 26-point reference is the latest in-snapshot maximum standard GP win plus fastest-lap bonus; values are capped at 1 for the normalized points term. No-start groups have no DPI. The weights are a transparent, subjective choice (wins 40%, podiums 30%, points 20%, non-retirements 10%); wins also contribute to podiums and points. Compared with the previous mixed-unit, competing formulas, the DPI is now bounded 0–100, with the same definition in season exports, rankings, comparison cards and the radar chart. It still favors strong cars and dominant eras, may reward sanctioned outcomes through the non-retirement component, and is unstable with small samples. It is **not** a validated measure of driver skill.

## Five dashboard tabs

- **Driver Analysis** — GP win leaders, podium rates and filtered GP point trends.
- **Constructor Analysis** — distinct constructor GP wins, retirement rate and GP point trends.
- **Positions Gained** — eligible net-change rankings, result highlights and grid/finish scatter.
- **Pit Stop Analysis** — stop-weighted recorded duration by constructor, recorded stop count vs finish and yearly duration box plots.
- **Driver Comparison** — two distinct drivers, six comparison KPIs, normalized radar, consistent DPI rankings and one head-to-head table.

The year and constructor filters apply to **all** tabs and headline KPIs. Clearing the team selection means all teams. The comparison cohort, charts and metrics change together; no matches and fewer than two available starters are handled explicitly.

## Analytical limitations and next steps

The status lookup is imperfect; physical starts and physical finishes cannot always be inferred from result metadata, especially for historical shared drives. Pit-duration comparisons are influenced by circuit layouts, interruptions, weather and strategy; the timing sample threshold excludes some long stops and results are subject to selection. Finish-only metrics omit retirements and can create survivorship bias. GP points are not normalized across scoring eras. Original snapshot provenance, licence, source freshness and championship adjustments need independent verification. Future work: compare season-specific metrics and modern-era subsets, add official standings explicitly as a separate analysis, and verify a live deployment on a supported environment.

See [AUDIT_REPORT.md](AUDIT_REPORT.md) for the repair findings, actual verification results and known blockers.

## Author

Utsav Thakur · B.Sc. Computer Science (Data Science), DIT University
