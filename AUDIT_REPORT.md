# F1 analytics repository audit and repair
**Baseline:** `main`, commit `c3dc6df` (Fix Streamlit PyArrow and NumPy compatibility).
**Working branch:** `audit/f1-correctness-20261231`, local only.
**Scope:** Dashboard, raw and processed CSV schemas, data construction, all five notebooks, runtime dependencies and documentation. No raw datasets or notebooks deleted. No GitHub push or deployment performed.

## 1. Repair plan

1. Inspect the real source, data keys and metric contracts; distinguish source oddities from duplicate records.
2. Implement shared validated data/metric functions and an idempotent raw-to-processed pipeline.
3. Refactor the existing five-tab UI and its charts with uniform filters, clear denominators and empty-state handling.
4. Make notebooks portable and dependent on the same definitions; regenerate committed outputs.
5. Verify small deterministic cases, frozen data reconciliation, actual Streamlit code and notebook cells. Package an isolated branch for review.

## 2. Confirmed findings and fixes

Locations refer to the original baseline file lines/cell indices (not the new line numbers). Severity: **high** = materially incorrect data or misleading analytics; **medium** = inconsistent presentation, broken/restricted operation, or maintainability; **low** = redundant or stale material.

| Severity | Original location | Finding and evidence | Implemented fix |
|---|---|---|---|
| High | `DashBoard/streamlit_app.py` 60–73, 338–354; notebook 02 cell 6 | App treated positionOrder > 0 as finishing. All 26,759 rows satisfy it, so the constructor retirement rate was zero. Notebook counted only statusId=1, treating 7,487 lapped-status records as nonfinishers. | Map status IDs to labels; separate finish-status, official classification, inferred start, retirement, excluded and ambiguous unclassified outcomes. One shared DNF numerator/denominator. |
| High | App 235–246, 599–616; notebook 02 cells 3–8 | Using positionOrder for podium and mean finish uses an ordering field even for non-classified results. In snapshot 13 classified positions differ from positionOrder; previous podium rule counted 3,397 records vs 3,396 correctly classified podium credits. | Use official numeric position with appropriate classification flag; finish average includes finish-status classified records only and is computed at result level. |
| High | App 69–73, 391–490; notebook 02 cell 5, notebook 03 cell 4 | Invalid grid zero and nonfinishers included in app's net-change values; explanation claimed isolation of overtaking/driver skill. Notebook excluded grid zero but still included retirements. Minimum sample used all entries, not eligible changes. | Positive grid and finish-status classified position, null otherwise; threshold uses valid observations; one bounded scatter sample and explicit interpretation. |
| High | App 599–668 | Driver comparison used every season, equal-weighted seasonal average positions, two contradictory DPI equations and mixed units; points/race was not normalized. | Recompute from filtered result records; central 0–100 DPI (weights and limitations in README); no duplicate calculation. |
| High | App 116–156, 193–299, 305–385, 410–589, 599–649 | Team filter affected only some charts; comparison ignored time and team filters. | Single result filter used by all five tabs and top KPIs, with filtered dynamic aggregates and distinct comparison choices. |
| High | Notebook 01 cells 4–10, notebook 02 cells 9–10; processedmaster_df.csv schema | Four duplicated pit aggregate column pairs (_x/_y) were exactly equal. Joins lacked validation; notebook 02 joined the same aggregation into an already enriched table. Result grain is unique resultId, but 91 additional race/driver rows occur from historical source records, not exact duplicate IDs. | Preserve raw result records and dimension key constraints. Aggregate stops once; reject ambiguous matched keys; attach once. Regenerated five processed tables with no paired suffix fields. |
| High | App 316–324; notebook 02 cell 8 | Constructor wins summed driver winner rows; 1,128 credited driver wins across 1,125 GPs (three historical shared wins). Old "total_races" counted result rows rather than distinct team races. | Constructor wins count unique winning GPs; distinguish result entries, inferred starts, distinct GPs and started GPs. Shared-drive podium credits are distinct team race/position slots. |
| High | Notebook 01 cell 9; app 501–589, notebook 05 cells 1–4 | 11,371 raw pit rows vs 10,854 old clean rows; conversion of display duration to numeric lost multi-minute strings and then outliers were dropped before counting stops. App averaged driver-race means equally, not stop-weighted. "Fastest pit crew" erroneously equates pit-lane duration with stationary service. Different filters applied to box plot and team comparison. | Use milliseconds; preserve 11,371 valid stops (5,575 driver-race groups), count all valid stops, consistent >0 to ≤60s timing subset (10,854 stops), stop-weighted mean and sample counts. Label strategy as descriptive, not causal. |
| Medium | App 743–748, 639–657, 466–468 | Division by zero in radar if no wins/points, selectbox index 1 could be invalid with fewer than two drivers, same driver selection called st.stop, scatter could sample more rows than its valid subset. | Safe relative values, unavailable finish shown as missing, distinct selector options; fewer than two starters and empty filters handled; sample min(valid rows, 2,000). |
| Medium | App 694–705, 804–869 | Points cast to int, silently dropping historical fractional scoring; comparison displayed same table twice. | Preserve fractional points on cards and table. One clear table. |
| Medium | App 2–20, 42–64, 138–172, 627–629, 804–888, 891–901 | Duplicate import, unused imports, debug DataFrame, duplicate Most Wins card, repeated DPI rounding/chart construction/comparison table and placeholder footer. | Shared data loader, chart helpers, focused tab render functions; exactly one top-level most-wins KPI, one ranking chart and one comparison table. Keep red header, original logo, five tabs and chart types. |
| High | Notebooks 01/02 and 03–05 loading cells | Hardcoded Colab mounts/paths, incorrect slash concatenation and root-file references; cannot run locally as written. Notebook 01 contains an obsolete exploratory merge before its later cleaning; old EDA findings include unverified causal statements. | Repo-root detection works from notebooks directory; use same shared pipeline/aggregation functions; keep charts, remove unsupported conclusions and clear stale outputs. Restore OLS descriptive chart with explicit statsmodels dev dependency. |
| Medium | App 44–60, 85–106; README structure and feature lists | Hardcoded repository-internal paths duplicated; README names wrong case/files and promises analyses of fastest laps/telemetry that the implementation does not perform. | Pathlib repository-relative paths, schema checks, helpful error on unreadable inputs, real layout/data scope/installation/metric contracts. Preserve historical screenshots but do not label them current. |
| Medium | Requirements, repo root | Notebooks relied on unlisted notebook/kernel and OLS dependencies; no tests in baseline. Runtime dependencies already pinned with NumPy 1.26.4 and PyArrow 25.0.1. | Preserve pinned application versions; dedicate dev requirements to pytest, notebook validation/execution, ipykernel and statsmodels; add .gitignore, deterministic tests and notebook checker. |

**Non-issues / boundaries:** Raw result IDs were unique; raw pit keys were unique and all pit race/driver pairs matched uniquely. The old winner positionOrder rule happened to agree with numeric winners in this snapshot; using classified numeric position is the explicit definition rather than relying on luck. No predictive model exists, so no train/test data leakage was found. Finish and pit-outcome relationships are contemporaneous, not features for a prospective model. Unused raw tables were schema-inspected and left untouched.

## 3. Reconciliation and known examples

These numbers were recomputed from the checked-in raw data, not invented performance claims.

| Check | Result |
|---|---|
| Raw / regenerated result rows | 26,759 / 26,759; unique resultId, 1,125 represented GPs (1950–2024) |
| Extra rows under race-driver key | 91; retained; observed from 1950–1978 |
| Finish-status records | 15,161 = 7,674 “Finished” + 7,487 lapped-status records |
| Outcome counts | 9,680 retirement; 1,590 non-start; 172 unclassified; 143 excluded starts; 13 excluded with unknown start |
| Inferred result-entry starts | 25,156; 9,680 retirement statuses; not official individual starts |
| Eligible grid-to-finish observations | 15,079; excludes zero grids, retirement/exclusion and unclassified positions |
| Driver win-credit rows vs team GP wins | 1,128 vs 1,125; three shared GPs handled without deleting driver credits |
| Raw / aggregated GP points | 53,187.05 across raw results; same total in driver and constructor aggregations |
| Pit records / grouped race-driver keys | 11,371 / 5,575; all stop counts reconcile and all keys match uniquely |
| Pit timing sample | 10,854 stops with durations ≤60s; other valid durations retained in count |
| Driver / constructor season tables | 3,211 / 1,111 rows |

Representative independent comparison: Formula 1's [official 2024 race results](https://www.formula1.com/en/results/2024/races) confirm Max Verstappen won nine of 24 Grand Prix events. The [2024 season profile](https://www.formula1.com/nl-NL/latest/article/max-verstappen-10-f1-seasons-ranked-red-bull-toro-rosso.1T5S43hfEnKdnAyPGCTa74) lists 437 overall points. Raw GP results sum to 399 and the separate sprint CSV to 38 for Verstappen in 2024. The dashboard shows **399 GP result points**, deliberately not 437 championship points.

In the [official 2024 Abu Dhabi GP race result](https://www.formula1.com/en/results/2024/races/1252/abudhabil/race-result), Lando Norris wins, Max Verstappen is sixth and Alexander Albon is a lap down. The regenerated data agree: Norris winner = 1, Verstappen official finish = 6 (grid 4 → net change −2 in the raw snapshot), Albon finish-status flag = 1. These representative checks do not independently certify every historical row.

## 4. Modified and new files

| Status | Files | Purpose |
|---|---|---|
| Modified | `DashBoard/streamlit_app.py` | Refactored five-tab dashboard; shared filter, clear metric labels, empty states, one set of comparison components. |
| New | `DashBoard/analytics.py`, `DashBoard/__init__.py` | Shared data and KPI definitions, validation, filter, metrics and aggregations. |
| New | `DashBoard/pipeline.py` | Deterministic pipeline that reads raw and generates five processed files. |
| Regenerated | `Data/Processed/processedmaster_df.csv`, `processeddriver_season_stats.csv`, `processedconstructor_season_stats.csv`, `processedpit_agg.csv`, `processedpit_stops_clean.csv` | Consistent schema/grain; explicit KPI meanings; one pit merge. |
| Modified | All five `NoteBooks/01_data_cleaning.ipynb` through `05_pit_stop_analysis.ipynb` | Local path bootstrap, shared logic, previous EDA chart features, accurate titles and limitations. |
| New | `tests/test_analytics.py`, `tests/test_dashboard.py` | Deterministic metrics, keys, missing/malformed data, real Streamlit AppTest scenarios and full-snapshot reconciliation. |
| New | `requirements-dev.txt`, `scripts/verify_notebooks.py`, `.gitignore` | Development dependencies, notebook verification and ignore transient outputs. |
| Modified | `requirements.txt`, `README.md` | Runtime pins unchanged; clarify Python support and document actual current project. |
| New | `AUDIT_REPORT.md` | This report. |

## 5. Verification log

**Environment:** Python 3.12.16; repository's pinned Streamlit 1.35.0, Pandas 2.2.2, NumPy 1.26.4, Plotly 5.22.0, PyArrow 25.0.1. No model/deployment services needed.

| Check | Result |
|---|---|
| Install runtime/dev requirements | Passed. `pip check` reported no broken requirements in the test environment. |
| `python -m DashBoard.pipeline` | Passed. Regenerated all five CSVs. |
| `python -m pytest -q` | **22 passed**, 0 failed, 0 skipped, 2 dependency deprecation warnings (protobuf on Python 3.12), final run 13.29 seconds. |
| Streamlit AppTest | Default four KPI cards and six comparison metrics; 5 tab labels; 2024 Red Bull filtered (24 races, 2 drivers); comparison changes; historical 1950; no matching selection; single-driver cohort. No UI exceptions in tested runs. |
| Streamlit local server | Started on loopback; /_stcore/health returned `ok`. Stopped after test. |
| `python scripts/verify_notebooks.py --cells` | **All five notebooks passed** nbformat validation and independent IPython code-cell execution, including figure creation and notebook 02 regeneration. |
| Separate Jupyter kernel (nbclient default) | **Blocked:** local kernel process could not create the required TCP/IPC sockets in this execution environment (kernel died before kernel_info). The alternate real code-cell execution passed. Full notebook client/transport still needs checking on a normal laptop. |
| Python compilation and whitespace check | Passed: all source and test modules compile; final Git diff passes whitespace validation. |
| Browser rendering/screenshot | **Not verified:** local Streamlit app executed and server was healthy, but headless Chromium binary was missing, so a new visual screenshot could not be captured. No old chart is misrepresented as current. |
| Remote Streamlit deployment / Python 3.11 | Not checked; no push/deploy authorized. |

## 6. Run locally and review

See the README for PowerShell/macOS/Linux commands. The minimal workflow after cloning/extracting the audited copy is:

```bash
python -m pip install -r requirements-dev.txt
python -m DashBoard.pipeline
python -m pytest -q
python scripts/verify_notebooks.py
python -m streamlit run DashBoard/streamlit_app.py
```

The source-only copy has the original raw data and regenerated outputs; no hidden credentials, virtual environment or remote deployment. Review the change on the local branch before approving any future push.

## 7. Remaining limitations and recommended next improvements

- Verify historical raw dataset provenance/licence and any data updates; use official references for disputed results. The source has 91 extra historical race-driver records and some classification/status contradictions. The inferred entry-start metric is explicit, not a substitute for official starts; historical shared-drive handling could be extended with car/entry-specific identifiers and bespoke race rules.
- Verify separated Jupyter kernel execution and visual browser rendering on the user's Windows laptop. Confirm Streamlit Cloud uses Python 3.11 or 3.12 before any deployment.
- Add an explanation of sample sizes / uncertainty for the DPI in interviews. Different scoring eras, car performance, sanctions, overlapping components and small samples mean the index is a heuristic. It is not a prediction or causal score.
- For a future distinct championship analysis, reconcile the raw standings, sprint results, and deductions separately rather than claiming GP result-point sums equal championships.
- For pit strategy, segment by circuit, race and comparable conditions before interpretation. Recorded pit-lane duration is not a crew-only time. The short-duration sample and classified-finish subset are selective; the charts cannot show whether a strategy causes a better result.
- Retain the current five tabs and chart intent; prioritize code clarity and evidence over adding further features.
