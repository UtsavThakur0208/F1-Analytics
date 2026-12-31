"""Shared, testable definitions for the historical Grand Prix analysis.

The source resultId is the grain. Historical shared drives and multiple
entries by a driver in one GP are retained, not treated as duplicate data.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "Data" / "Raw"
PROCESSED = ROOT / "Data" / "Processed"
PIT_KEY = ["raceId", "driverId"]
# Consistent duration sample for both timing charts; counts still use all stops.
PIT_MAX_SECONDS = 60
NON_START = {"Did not qualify", "Did not prequalify", "107% Rule"}
EXCLUDED = {"Disqualified", "Excluded", "Underweight"}
# The remaining observed retirement/incident labels in this frozen lookup.
# New labels require a conscious mapping decision, not a silent DNF default.
RETIREMENT = {
    "Accident", "Alternator", "Axle", "Battery", "Brake duct", "Brakes",
    "Broken wing", "CV joint", "Chassis", "Clutch", "Collision",
    "Collision damage", "Cooling system", "Crankshaft", "Damage", "Debris",
    "Differential", "Distributor", "Driver Seat", "Driver unwell", "Driveshaft",
    "Drivetrain", "ERS", "Electrical", "Electronics", "Engine", "Engine fire",
    "Engine misfire", "Exhaust", "Eye injury", "Fatal accident", "Fire",
    "Front wing", "Fuel", "Fuel leak", "Fuel pipe", "Fuel pressure", "Fuel pump",
    "Fuel rig", "Fuel system", "Gearbox", "Halfshaft", "Handling",
    "Heat shield fire", "Hydraulics", "Ignition", "Illness", "Injection",
    "Injured", "Injury", "Launch control", "Magneto", "Mechanical",
    "Not restarted", "Oil leak", "Oil line", "Oil pipe", "Oil pressure",
    "Oil pump", "Out of fuel", "Overheating", "Physical", "Pneumatics",
    "Power Unit", "Power loss", "Puncture", "Radiator", "Rear wing",
    "Refuelling", "Retired", "Safety", "Safety belt", "Safety concerns",
    "Seat", "Spark plugs", "Spun off", "Stalled", "Steering", "Supercharger",
    "Suspension", "Technical", "Throttle", "Track rod", "Transmission",
    "Turbo", "Tyre", "Tyre puncture", "Undertray", "Vibrations", "Water leak",
    "Water pipe", "Water pressure", "Water pump", "Wheel", "Wheel bearing",
    "Wheel nut", "Wheel rim", "Withdrew",
}
DPI_WEIGHTS = {"win_rate": .4, "podium_rate": .3, "points": .2, "reliability": .1}
# Maximum GP points per driver in the latest scoring era represented (25 + 1).
DPI_POINTS_SCALE = 26.0


class DataError(ValueError):
    """Missing, malformed or inconsistent input data."""


def require_columns(frame, columns, label):
    missing = sorted(set(columns) - set(frame.columns))
    if missing:
        raise DataError(f"{label}: missing columns {', '.join(missing)}")


def require_unique(frame, keys, label):
    require_columns(frame, keys, label)
    if frame[keys].isna().any().any() or frame.duplicated(keys).any():
        raise DataError(f"{label}: null or duplicate key {keys}")


def numeric(frame, columns, label, nullable=()):
    """Reject malformed non-null values; allow only declared missing columns."""
    require_columns(frame, columns, label)
    out = frame.copy()
    for col in columns:
        values = out[col].replace(r"\N", np.nan)
        parsed = pd.to_numeric(values, errors="coerce")
        if (values.notna() & parsed.isna()).any() or np.isinf(parsed).any():
            raise DataError(f"{label}: malformed numeric column {col}")
        if col not in nullable and parsed.isna().any():
            raise DataError(f"{label}: missing numeric value in {col}")
        out[col] = parsed
    return out


def read_csv(path):
    try:
        return pd.read_csv(path, na_values=[r"\N"])
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise DataError(f"Cannot read {path.name}: {exc}") from exc


def lookup_join(left, right, key, label):
    """Attach a dimension without multiplying or losing any result rows."""
    require_unique(right, [key], label)
    require_columns(left, [key], "result table")
    if left[key].isna().any():
        raise DataError(f"{label}: missing foreign key {key}")
    overlaps = (set(left.columns) & set(right.columns)) - {key}
    if overlaps:
        raise DataError(f"{label}: overlapping columns {sorted(overlaps)}")
    try:
        merged = left.merge(right, on=key, how="left", validate="many_to_one",
                            indicator=True)
    except (ValueError, pd.errors.MergeError) as exc:
        raise DataError(f"{label}: invalid join: {exc}") from exc
    if not merged["_merge"].eq("both").all():
        raise DataError(f"{label}: unmatched {key}")
    return merged.drop(columns="_merge")


def result_metrics(results, statuses):
    """Status-based finish/retirement proxy and official classification.

    'Finished' and '+N Lap(s)' are finish-status records; classification is
    separately determined by the source numeric position. A retirement can
    still be classified. DNS/qualification failures and sanctions without
    evidence of starting are not starts. DSQ/excluded and unclassified
    starters are separate from mechanical/incident retirement (DNF).
    """
    required = ["resultId", "raceId", "driverId", "constructorId", "grid",
                "position", "positionOrder", "points", "laps", "statusId"]
    require_columns(results, required, "results")
    r = numeric(results, required, "results", nullable=("position",))
    require_unique(r, ["resultId"], "results")
    for col in ["resultId", "raceId", "driverId", "constructorId", "statusId", "positionOrder"]:
        if r[col].le(0).any() or r[col].mod(1).ne(0).any():
            raise DataError(f"results: invalid positive integer {col}")
    for col in ["grid", "laps"]:
        if r[col].lt(0).any() or r[col].mod(1).ne(0).any():
            raise DataError(f"results: invalid nonnegative integer {col}")
    if r["position"].dropna().le(0).any() or r["position"].dropna().mod(1).ne(0).any():
        raise DataError("results: invalid classified position")
    require_columns(statuses, ["statusId", "status"], "status lookup")
    status = numeric(statuses[["statusId", "status"]], ["statusId"], "status lookup")
    if not status["status"].map(lambda value: isinstance(value, str) and bool(value.strip())).all():
        raise DataError("status lookup: missing or malformed status label")
    r = lookup_join(r, status, "statusId", "status lookup")
    s = r["status"].str.strip()
    finish = s.eq("Finished") | s.str.fullmatch(r"\+\d+ Laps?")
    excluded = s.isin(EXCLUDED)
    not_started = s.isin(NON_START) | (s.eq("Withdrew") & r["laps"].eq(0))
    # Without laps or a grid slot, an exclusion does not establish a start.
    uncertain_start = excluded & r["laps"].eq(0) & r["grid"].eq(0)
    unclassified = s.eq("Not classified")
    unknown = ~(finish | not_started | excluded | unclassified | s.isin(RETIREMENT))
    if unknown.any():
        raise DataError(f"Unmapped result status: {sorted(s[unknown].unique())}")
    # Zero-lap accidents / faults can still be first-lap retirements.
    r["outcome"] = np.select(
        [finish, not_started, uncertain_start, excluded, unclassified],
        ["finish_status", "non_start", "excluded_start_unknown", "excluded", "unclassified"],
        default="retirement",
    )
    r["did_start"] = (~(not_started | uncertain_start)).astype(int)
    r["did_finish"] = finish.astype(int)
    r["is_dnf"] = r["outcome"].eq("retirement").astype(int)
    r["is_classified"] = (r["position"].notna() &
                          ~(not_started | excluded | unclassified)).astype(int)
    r["is_winner"] = (r["is_classified"].eq(1) & r["position"].eq(1)).astype(int)
    r["podium_finish"] = (r["is_classified"].eq(1) & r["position"].between(1, 3)).astype(int)
    r["top10_finish"] = (r["is_classified"].eq(1) & r["position"].between(1, 10)).astype(int)
    r["finish_position"] = r["position"].where(finish & r["is_classified"].eq(1))
    r["valid_grid"] = r["grid"].where(r["grid"].gt(0) & r["did_start"].eq(1))
    r["positions_gained"] = r["valid_grid"] - r["finish_position"]
    return r


def clean_results(raw_dir=RAW):
    """Read results and dimension CSVs; validate result and dimension keys."""
    raw_dir = Path(raw_dir)
    results = read_csv(raw_dir / "results.csv")
    result_cols = ["resultId", "raceId", "driverId", "constructorId", "grid",
                   "position", "positionOrder", "points", "laps", "statusId",
                   "fastestLapTime", "fastestLapSpeed"]
    require_columns(results, result_cols, "results")
    master = result_metrics(results[result_cols], read_csv(raw_dir / "status.csv"))
    master = numeric(master, ["fastestLapSpeed"], "results", nullable=("fastestLapSpeed",))
    dimensions = [
        ("races", "raceId", ["raceId", "year", "round", "name", "date"], {"name": "race_name"}),
        ("drivers", "driverId", ["driverId", "driverRef", "forename", "surname", "nationality", "dob"],
         {"driverRef": "driver_ref", "nationality": "driver_nationality"}),
        ("constructors", "constructorId", ["constructorId", "name", "nationality"],
         {"name": "constructor_name", "nationality": "constructor_nationality"}),
    ]
    for name, key, cols, rename in dimensions:
        lookup = read_csv(raw_dir / f"{name}.csv")
        require_columns(lookup, cols, name)
        lookup = numeric(lookup[cols], [key], name).rename(columns=rename)
        master = lookup_join(master, lookup, key, name)
    master = numeric(master, ["year", "round"], "races")
    master["driver_name"] = master["forename"] + " " + master["surname"]
    if master[["driver_name", "constructor_name", "race_name"]].isna().any().any():
        raise DataError("Missing driver, constructor or race label")
    master["date"] = pd.to_datetime(master["date"], errors="raise")
    master["dob"] = pd.to_datetime(master["dob"], errors="coerce")
    return master


def clean_pit_stops(pits):
    """Use numeric milliseconds, including durations stored as m:ss strings."""
    cols = PIT_KEY + ["stop", "lap", "milliseconds"]
    require_columns(pits, cols, "pit stops")
    out = numeric(pits[cols], cols, "pit stops")
    require_unique(out, PIT_KEY + ["stop"], "pit stops")
    if out[cols].le(0).any().any() or out[cols].mod(1).ne(0).any().any():
        raise DataError("pit stops: expected positive integer keys, lap and milliseconds")
    out["duration"] = out["milliseconds"] / 1000
    return out


def pit_aggregates(pits):
    require_unique(pits, PIT_KEY + ["stop"], "pit stops")
    return pits.groupby(PIT_KEY, as_index=False).agg(
        total_stops=("stop", "size"),
        avg_stop_time=("duration", "mean"),
        min_stop_time=("duration", "min"),
        total_pit_time=("duration", "sum"),
    )


def attach_pit_aggregates(master, agg):
    """Merge once; historical ambiguous result keys cannot receive pit records."""
    require_unique(master, ["resultId"], "master")
    require_unique(agg, PIT_KEY, "pit aggregates")
    overlap = set(master.columns) & (set(agg.columns) - set(PIT_KEY))
    if overlap:
        raise DataError(f"Pit aggregates already present: {sorted(overlap)}")
    # Repeated historical race-driver keys are safe only if no pit data match.
    match = master[PIT_KEY].merge(agg[PIT_KEY], on=PIT_KEY, how="inner")
    require_unique(match, PIT_KEY, "pit-to-result matched keys")
    if len(match) != len(agg):
        raise DataError("pit aggregate has no matching result")
    return master.merge(agg, on=PIT_KEY, how="left", validate="many_to_one")


def filter_results(master, years, constructors=None):
    """An empty constructor selection means all constructors in selected years."""
    if len(years) != 2 or years[0] > years[1]:
        raise DataError("Select a valid year range")
    mask = master["year"].between(*years)
    if constructors:
        mask &= master["constructor_name"].isin(constructors)
    return master.loc[mask].copy()


def safe_rate(numerator, denominator):
    return numerator / denominator.where(denominator.gt(0))


def calculate_dpi(stats):
    """0–100 heuristic on result-entry starts, not an era-adjusted skill score."""
    win = stats["win_rate"].clip(0, 1)
    podium = stats["podium_rate"].clip(0, 1)
    points = (stats["points_per_start"] / DPI_POINTS_SCALE).clip(0, 1)
    reliability = (1 - stats["dnf_rate"]).clip(0, 1)
    return 100 * (DPI_WEIGHTS["win_rate"] * win + DPI_WEIGHTS["podium_rate"] * podium
                  + DPI_WEIGHTS["points"] * points + DPI_WEIGHTS["reliability"] * reliability)


def aggregate_results(frame, entity="driver", by_year=False):
    """Aggregate result-entry starts consistently; team wins count distinct GPs."""
    if entity not in {"driver", "constructor"}:
        raise ValueError("entity must be driver or constructor")
    names = [f"{entity}Id", f"{entity}_name"] + (["year"] if by_year else [])
    agg = frame.groupby(names, as_index=False, sort=True).agg(
        result_entries=("resultId", "size"),
        distinct_races=("raceId", "nunique"),
        starts=("did_start", "sum"),
        total_wins=("is_winner", "sum"),
        total_podiums=("podium_finish", "sum"),
        total_points=("points", "sum"),
        total_top10=("top10_finish", "sum"),
        avg_position=("finish_position", "mean"),
        valid_finishes=("finish_position", "count"),
        avg_grid=("valid_grid", "mean"),
        avg_pos_gained=("positions_gained", "mean"),
        valid_positions=("positions_gained", "count"),
        total_dnf=("is_dnf", "sum"),
        total_finish_status=("did_finish", "sum"),
    )
    if entity == "constructor":
        wins = (frame.loc[frame["is_winner"].eq(1), names + ["raceId"]]
                .drop_duplicates().groupby(names).size().rename("race_wins").reset_index())
        agg = agg.merge(wins, on=names, how="left", validate="one_to_one")
        agg["total_wins"] = agg.pop("race_wins").fillna(0).astype(int)
        # Shared drives may have multiple podium result records; team podium
        # count represents distinct classified race/position podium slots.
        podiums = (frame.loc[frame["podium_finish"].eq(1), names + ["raceId", "position"]]
                   .drop_duplicates().groupby(names).size().rename("team_podiums").reset_index())
        agg = agg.merge(podiums, on=names, how="left", validate="one_to_one")
        agg["total_podiums"] = agg.pop("team_podiums").fillna(0).astype(int)
        # Team win rate is per GP with at least one inferred start.
        start_races = (frame.loc[frame["did_start"].eq(1), names + ["raceId"]]
                       .drop_duplicates().groupby(names).size().rename("started_races").reset_index())
        agg = agg.merge(start_races, on=names, how="left", validate="one_to_one")
        agg["started_races"] = agg["started_races"].fillna(0).astype(int)
        agg["win_rate"] = safe_rate(agg["total_wins"], agg["started_races"])
    else:
        agg["win_rate"] = safe_rate(agg["total_wins"], agg["starts"])
    agg["podium_rate"] = safe_rate(agg["total_podiums"], agg["starts"])
    agg["dnf_rate"] = safe_rate(agg["total_dnf"], agg["starts"])
    agg["points_per_start"] = safe_rate(agg["total_points"], agg["starts"])
    if entity == "driver":
        agg["DPI"] = calculate_dpi(agg)
    return agg


def filtered_pit_stops(pits, filtered):
    """Attach stop-level data to selected, unambiguous GP results only."""
    keys = filtered[PIT_KEY + ["year", "constructor_name", "driver_name",
                               "race_name", "finish_position"]]
    matched = keys.merge(pits[PIT_KEY].drop_duplicates(), on=PIT_KEY, how="inner")
    require_unique(matched, PIT_KEY, "selected pit result keys")
    require_unique(pits, PIT_KEY + ["stop"], "pit stops")
    return pits.merge(matched, on=PIT_KEY, how="inner", validate="many_to_one")


def timing_sample(pits):
    return pits.loc[pits["duration"].gt(0) & pits["duration"].le(PIT_MAX_SECONDS)].copy()


def radar_values(driver, stats):
    """Normalize to current cohort, safely when the cohort's maximum is zero."""
    def relative(col):
        maximum = stats[col].max()
        return float(driver[col] / maximum) if pd.notna(maximum) and maximum > 0 else 0.0
    finish = driver["avg_position"]
    best = stats["avg_position"].min()
    return [relative("total_wins"), relative("total_podiums"), relative("total_points"),
            float(best / finish) if pd.notna(finish) and finish > 0 else None,
            float(driver["DPI"] / 100) if pd.notna(driver["DPI"]) else None]


def load_dashboard_data(processed_dir=PROCESSED):
    """Read only the two processed grains used by the dashboard; validate schema."""
    directory = Path(processed_dir)
    master = read_csv(directory / "processedmaster_df.csv")
    pits = read_csv(directory / "processedpit_stops_clean.csv")
    cols = ["resultId", "raceId", "driverId", "constructorId", "year", "grid",
            "position", "points", "did_start", "did_finish", "is_classified", "is_dnf",
            "is_winner", "podium_finish", "top10_finish", "finish_position", "valid_grid",
            "positions_gained", "total_stops"]
    master = numeric(master, cols, "processed master",
                     nullable=("position", "finish_position", "valid_grid", "positions_gained", "total_stops"))
    require_columns(master, ["driver_name", "constructor_name", "race_name", "outcome"], "processed master")
    require_unique(master, ["resultId"], "processed master")
    if master[["driver_name", "constructor_name", "race_name", "outcome"]].isna().any().any():
        raise DataError("Processed master has missing labels")
    for flag in ["did_start", "did_finish", "is_classified", "is_dnf", "is_winner", "podium_finish", "top10_finish"]:
        if not master[flag].isin([0, 1]).all():
            raise DataError(f"Processed master: invalid flag {flag}")
    if (master["is_dnf"] > master["did_start"]).any():
        raise DataError("Processed master: DNF without a start")
    if (master["did_finish"] > master["did_start"]).any() or (master["did_finish"] + master["is_dnf"] > 1).any():
        raise DataError("Processed master: inconsistent finish and retirement flags")
    if not np.allclose(master["positions_gained"], master["valid_grid"] - master["finish_position"],
                       equal_nan=True):
        raise DataError("Processed master: inconsistent net grid-to-finish change")
    pits = clean_pit_stops(pits)
    return master, pits
