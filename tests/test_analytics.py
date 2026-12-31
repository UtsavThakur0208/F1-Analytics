import numpy as np
import pandas as pd
import pytest

from DashBoard.analytics import (
    DataError, aggregate_results, attach_pit_aggregates, calculate_dpi,
    clean_pit_stops, filter_results, filtered_pit_stops, load_dashboard_data,
    lookup_join, pit_aggregates, radar_values, result_metrics, timing_sample,
)
from DashBoard.pipeline import build_tables, write_tables


@pytest.fixture
def statuses():
    return pd.DataFrame({
        "statusId": [1, 2, 3, 11, 54, 62, 81, 96],
        "status": ["Finished", "Disqualified", "Accident", "+1 Lap",
                   "Withdrew", "Not classified", "Did not qualify", "Excluded"],
    })


def make_results():
    # The raw numeric official position is not the same as positionOrder in
    # some historical GPs. Shared winners (drivers 10 and 11) are preserved.
    return pd.DataFrame([
        # result, race, driver, constructor, grid, official position, order, pts, laps, status
        (1, 100, 10, 20, 5, 1, 1, 12.5, 60, 1),
        (2, 100, 11, 20, 5, 1, 1, 12.5, 60, 1),
        (3, 100, 12, 21, 0, 2, 2, 18, 59, 11),
        (4, 100, 13, 21, 3, np.nan, 3, 0, 0, 3),
        (5, 100, 14, 22, 0, np.nan, 5, 0, 0, 81),
        (6, 101, 10, 20, 2, 4, 3, 12, 60, 1),
        (7, 101, 11, 20, 3, 5, 5, 0, 50, 3),  # classified retirement
        (8, 101, 12, 21, 1, np.nan, 6, 0, 60, 2),
        (9, 101, 13, 21, 2, np.nan, 7, 0, 45, 62),
        (10, 101, 14, 22, 0, np.nan, 8, 0, 0, 96),
        (11, 101, 15, 22, 0, np.nan, 9, 0, 0, 54),
    ], columns=["resultId", "raceId", "driverId", "constructorId", "grid", "position",
                "positionOrder", "points", "laps", "statusId"])


@pytest.fixture
def master(statuses):
    r = result_metrics(make_results(), statuses)
    r["driver_name"] = "Driver " + r["driverId"].astype(str)
    r["constructor_name"] = "Team " + r["constructorId"].astype(str)
    r["year"] = r["raceId"].map({100: 2023, 101: 2024})
    r["race_name"] = "GP " + r["raceId"].astype(str)
    return r


def test_winner_official_position_and_shared_winners(master):
    assert master.loc[master["is_winner"].eq(1), "resultId"].tolist() == [1, 2]
    assert not master.loc[master.resultId.eq(4), "podium_finish"].item()
    assert not master.loc[master.resultId.eq(6), "podium_finish"].item()  # order=3, official=4


def test_finishing_classification_and_dnf_separate(master):
    by_id = master.set_index("resultId")
    assert by_id.loc[3, "did_finish"] == 1  # lapped finisher
    assert by_id.loc[3, "is_classified"] == 1
    assert by_id.loc[4, ["did_start", "is_dnf", "did_finish"]].tolist() == [1, 1, 0]
    assert by_id.loc[7, ["is_classified", "is_dnf", "did_finish"]].tolist() == [1, 1, 0]
    assert by_id.loc[5, ["did_start", "is_dnf"]].tolist() == [0, 0]
    assert by_id.loc[8, ["did_start", "is_dnf"]].tolist() == [1, 0]
    assert by_id.loc[9, "outcome"] == "unclassified"
    assert by_id.loc[10, "outcome"] == "excluded_start_unknown"
    assert by_id.loc[11, "outcome"] == "non_start"


def test_positions_gained_eligible_only(master):
    m = master.set_index("resultId")
    assert m.loc[1, "positions_gained"] == 4
    assert m.loc[6, "positions_gained"] == -2  # official position 4, not order 3
    assert pd.isna(m.loc[3, "positions_gained"])  # grid zero
    assert pd.isna(m.loc[7, "positions_gained"])  # classified retirement
    assert pd.isna(m.loc[4, "positions_gained"])  # retired row with positive order


def test_driver_aggregation_rates_fractional_points(master):
    d = aggregate_results(master).set_index("driverId")
    assert d.loc[10, "starts"] == 2
    assert d.loc[10, "total_points"] == 24.5
    assert d.loc[10, "avg_position"] == 2.5
    assert d.loc[10, "valid_positions"] == 2
    assert d.loc[10, "win_rate"] == .5
    assert d.loc[11, "dnf_rate"] == .5
    assert d.loc[11, "avg_position"] == 1  # classified retirement excluded
    assert pd.isna(d.loc[14, "DPI"])


def test_constructor_aggregation_shared_win_and_consistent_dnf(master):
    t = aggregate_results(master, "constructor").set_index("constructorId")
    assert t.loc[20, "total_wins"] == 1  # two shared driver result rows
    assert t.loc[20, "total_podiums"] == 1
    assert t.loc[20, "total_points"] == 37
    assert t.loc[20, "starts"] == 4
    assert t.loc[20, "started_races"] == 2
    assert t.loc[20, "dnf_rate"] == .25
    assert t.loc[20, "win_rate"] == .5
    assert pd.isna(t.loc[22, "dnf_rate"])
    assert t["total_dnf"].sum() == aggregate_results(master)["total_dnf"].sum()


def test_dpi_formula_is_bounded_and_identical_for_single_season(master):
    d = aggregate_results(master)
    pd.testing.assert_series_equal(d["DPI"], calculate_dpi(d), check_names=False)
    expected = 100 * (.4*.5 + .3*.5 + .2*(24.5/2/26) + .1)
    assert d.loc[d.driverId.eq(10), "DPI"].item() == pytest.approx(expected)
    assert d["DPI"].dropna().between(0, 100).all()
    one = filter_results(master, (2023, 2023))
    pd.testing.assert_series_equal(
        aggregate_results(one)["DPI"], aggregate_results(one, by_year=True)["DPI"],
        check_names=False,
    )


def test_filter_year_team_empty_and_invalid(master):
    selected = filter_results(master, (2024, 2024), ["Team 20"])
    assert selected.resultId.tolist() == [6, 7]
    assert aggregate_results(selected).total_points.sum() == 12
    assert filter_results(master, (2024, 2024), []).year.eq(2024).all()
    empty = filter_results(master, (1900, 1901))
    assert empty.empty
    assert aggregate_results(empty).empty
    assert aggregate_results(empty, "constructor", by_year=True).empty
    with pytest.raises(DataError, match="valid year"):
        filter_results(master, (2024, 2023))


def test_radar_all_zero_does_not_divide_by_zero(master):
    agg = aggregate_results(master.loc[master["driverId"].isin([13, 14])])
    driver = agg.loc[agg.driverId.eq(13)].iloc[0]
    values = radar_values(driver, agg)
    assert values[:3] == [0.0, 0.0, 0.0]
    assert values[3] is None
    assert all(value is None or np.isfinite(value) for value in values)


def test_validated_lookup_rejects_duplicate_and_unmatched_keys():
    results = pd.DataFrame({"driverId": [1, 1], "resultId": [11, 12]})
    dimension = pd.DataFrame({"driverId": [1], "name": ["A"]})
    joined = lookup_join(results, dimension, "driverId", "drivers")
    assert len(joined) == len(results)
    assert joined.resultId.is_unique
    with pytest.raises(DataError, match="duplicate key"):
        lookup_join(results, pd.concat([dimension, dimension]), "driverId", "drivers")
    with pytest.raises(DataError, match="unmatched"):
        lookup_join(results, dimension.assign(driverId=2), "driverId", "drivers")


def test_pit_counts_keep_long_stop_and_use_milliseconds(master):
    raw = pd.DataFrame({"raceId": [100, 100, 101], "driverId": [10, 10, 12],
                        "stop": [1, 2, 1], "lap": [20, 30, 15],
                        "duration": ["22.0", "1:35.000", "25.0"],
                        "milliseconds": [22000, 95000, 25000]})
    pits = clean_pit_stops(raw)
    assert pits.duration.tolist() == [22, 95, 25]
    assert len(timing_sample(pits)) == 2
    agg = pit_aggregates(pits)
    assert agg.loc[agg.raceId.eq(100), "total_stops"].item() == 2
    merged = attach_pit_aggregates(master, agg)
    assert len(merged) == len(master)
    assert merged.resultId.is_unique
    assert not any(c.endswith(("_x", "_y")) for c in merged)
    assert pd.isna(merged.loc[merged.resultId.eq(2), "total_stops"].item())
    matched = filtered_pit_stops(pits, filter_results(merged, (2023, 2023), ["Team 20"]))
    assert len(matched) == 2
    with pytest.raises(DataError, match="already present"):
        attach_pit_aggregates(merged, agg)


def test_pit_join_rejects_ambiguous_and_orphan_keys(master):
    pits = clean_pit_stops(pd.DataFrame({"raceId":[100], "driverId":[10], "stop":[1],
                                         "lap":[10], "milliseconds":[23000]}))
    duplicate = pd.concat([master, master.iloc[[0]].assign(resultId=999)], ignore_index=True)
    with pytest.raises(DataError, match="duplicate key"):
        attach_pit_aggregates(duplicate, pit_aggregates(pits))
    with pytest.raises(DataError, match="no matching"):
        attach_pit_aggregates(master, pit_aggregates(pits.assign(driverId=99)))
    with pytest.raises(DataError, match="duplicate key"):
        clean_pit_stops(pd.concat([pits, pits], ignore_index=True))


@pytest.mark.parametrize("change,match", [
    ({"grid": "broken"}, "malformed numeric"),
    ({"positionOrder": 0}, "invalid positive integer"),
    ({"statusId": 999}, "unmatched statusId"),
    ({"laps": None}, "missing numeric"),
])
def test_malformed_results(statuses, change, match):
    with pytest.raises(DataError, match=match):
        result_metrics(make_results().assign(**change), statuses)


def test_missing_column_duplicate_result_and_unmapped_label(statuses):
    with pytest.raises(DataError, match="missing columns"):
        result_metrics(make_results().drop(columns="grid"), statuses)
    with pytest.raises(DataError, match="duplicate key"):
        result_metrics(make_results().assign(resultId=1), statuses)
    altered = statuses.copy()
    altered.loc[altered.statusId.eq(1), "status"] = "unknown outcome"
    with pytest.raises(DataError, match="Unmapped result status"):
        result_metrics(make_results(), altered)
    with pytest.raises(DataError, match="malformed status label"):
        result_metrics(make_results(), statuses.assign(status=1))


def test_missing_and_malformed_processed(tmp_path, master):
    with pytest.raises(DataError, match="Cannot read"):
        load_dashboard_data(tmp_path)
    pd.DataFrame({"resultId": [1]}).to_csv(tmp_path/"processedmaster_df.csv", index=False)
    pd.DataFrame({"raceId": [1]}).to_csv(tmp_path/"processedpit_stops_clean.csv", index=False)
    with pytest.raises(DataError, match="missing columns"):
        load_dashboard_data(tmp_path)
    master.assign(total_stops=np.nan, is_dnf=2).to_csv(tmp_path/"processedmaster_df.csv", index=False)
    with pytest.raises(DataError, match="invalid flag is_dnf"):
        load_dashboard_data(tmp_path)


@pytest.fixture(scope="module")
def source_tables():
    return build_tables()


def test_full_snapshot_reconciles_and_regenerates(source_tables, tmp_path):
    m = source_tables["processedmaster_df.csv"]
    p = source_tables["processedpit_stops_clean.csv"]
    assert len(m) == 26759
    assert m.resultId.is_unique
    assert m.raceId.nunique() == 1125
    assert m.duplicated(["raceId", "driverId"]).sum() == 91
    assert m.year.min() == 1950 and m.year.max() == 2024
    assert len(p) == 11371
    assert m.total_stops.sum() == len(p)
    assert not any(c.endswith(("_x", "_y")) for c in m)
    assert aggregate_results(m, "constructor")["total_wins"].sum() == 1125
    assert (m.is_dnf <= m.did_start).all()
    # Validate all committed tables against independently regenerated bytes.
    write_tables(source_tables, tmp_path)
    from DashBoard.analytics import PROCESSED
    for name in source_tables:
        assert (tmp_path/name).read_text() == (PROCESSED/name).read_text(), name


def test_known_2024_examples(source_tables):
    m = source_tables["processedmaster_df.csv"]
    year = m[m.year.eq(2024)]
    max_stats = aggregate_results(year).set_index("driver_name").loc["Max Verstappen"]
    assert max_stats.total_wins == 9
    assert max_stats.distinct_races == 24
    # 399 is GP-only, not full championship points (437).
    assert max_stats.total_points == 399
    abu_dhabi = year[year.race_name.eq("Abu Dhabi Grand Prix")].set_index("driver_name")
    assert abu_dhabi.loc["Lando Norris", "is_winner"] == 1
    assert abu_dhabi.loc["Max Verstappen", "finish_position"] == 6
    assert abu_dhabi.loc["Max Verstappen", "positions_gained"] == -2
    assert abu_dhabi.loc["Alexander Albon", "did_finish"] == 1  # +1 lap
