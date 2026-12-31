"""Rebuild the committed processed tables from raw, local CSV snapshots."""
from pathlib import Path
import argparse

from .analytics import (RAW, PROCESSED, aggregate_results, attach_pit_aggregates,
                        clean_pit_stops, clean_results, pit_aggregates, read_csv)


def build_tables(raw_dir=RAW):
    master = clean_results(raw_dir)
    pits = clean_pit_stops(read_csv(Path(raw_dir) / "pit_stops.csv"))
    pit_agg = pit_aggregates(pits)
    master = attach_pit_aggregates(master, pit_agg)
    return {
        "processedmaster_df.csv": master,
        "processeddriver_season_stats.csv": aggregate_results(master, "driver", by_year=True),
        "processedconstructor_season_stats.csv": aggregate_results(master, "constructor", by_year=True),
        "processedpit_agg.csv": pit_agg,
        "processedpit_stops_clean.csv": pits,
    }


def write_tables(tables, output_dir=PROCESSED):
    path = Path(output_dir)
    path.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_csv(path / name, index=False, lineterminator="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--output", type=Path, default=PROCESSED)
    args = parser.parse_args()
    tables = build_tables(args.raw)
    write_tables(tables, args.output)
    for name, frame in tables.items():
        print(f"{name}: {len(frame):,} rows")


if __name__ == "__main__":
    main()
