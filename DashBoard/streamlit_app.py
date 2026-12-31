"""Formula 1 Analytics Dashboard: five views over a single filtered GP dataset."""
from pathlib import Path
import sys

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Streamlit can be launched from outside the repository.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from DashBoard.analytics import (  # noqa: E402
    DataError, PIT_MAX_SECONDS, aggregate_results, filter_results,
    filtered_pit_stops, load_dashboard_data, radar_values, timing_sample,
)

st.set_page_config(page_title="F1 Analytics Dashboard", page_icon="🏎️",
                   layout="wide", initial_sidebar_state="expanded")
st.markdown("""
<style>
.main-header {font-size:2.5rem;font-weight:700;color:#E10600;text-align:center;padding:10px 0;}
.sub-header {font-size:1.1rem;color:#666;text-align:center;margin-bottom:20px;}
</style>
""", unsafe_allow_html=True)


@st.cache_data
def load_data():
    return load_dashboard_data()


def chart(fig, height=400, **layout):
    """Keep the original chart styling in one place."""
    fig.update_layout(plot_bgcolor="white", height=height, **layout)
    st.plotly_chart(fig, use_container_width=True)


def rank_bar(data, value, label, color, *, horizontal=True, height=400,
             hover=None, labels=None):
    if data.empty:
        st.info("No eligible records for this view and sample threshold.")
        return
    fig = px.bar(data, x=value if horizontal else label,
                 y=label if horizontal else value,
                 orientation="h" if horizontal else "v",
                 color=value, color_continuous_scale=color, text=value,
                 hover_data=hover, labels=labels)
    fig.update_traces(textposition="outside")
    chart(fig, height, coloraxis_showscale=False,
          **({} if horizontal else {"xaxis_tickangle": -45}))


def points_trend(data, name):
    if data.empty:
        st.info("No point records for these selections.")
        return
    chart(px.line(data.sort_values("year"), x="year", y="total_points",
                  color=name, markers=True, labels={"total_points": "GP result points",
                  "year": "Year", name: "Driver" if name == "driver_name" else "Constructor"}))


def render_kpis(filtered, drivers):
    st.subheader("📈 Key Metrics for Selected Period")
    a, b, c, d = st.columns(4)
    a.metric("🏁 Total Races", f"{filtered['raceId'].nunique():,}")
    b.metric("👤 Unique Drivers", f"{filtered['driverId'].nunique():,}")
    c.metric("🏭 Constructors", f"{filtered['constructorId'].nunique():,}")
    winners = drivers.loc[drivers["total_wins"].gt(0)]
    if winners.empty:
        leader = "N/A"
    else:
        leaders = winners.loc[winners["total_wins"].eq(winners["total_wins"].max()), "driver_name"]
        leader = ", ".join(leaders.sort_values())
    d.metric("🏆 Most Wins", leader)
    st.caption("All tabs and KPIs use the same years and constructors. Races = distinct GPs represented; drivers and teams = distinct IDs in the source results.")


def render_drivers(filtered, drivers):
    st.header("Driver Performance Analysis")
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("🏆 Top Race Winners")
        top_n = st.slider("Show top N drivers", 5, 20, 10, key="winner_slider")
        data = drivers.loc[drivers["total_wins"].gt(0)].nlargest(top_n, "total_wins").sort_values("total_wins")
        rank_bar(data, "total_wins", "driver_name", "Reds",
                 labels={"total_wins": "GP wins", "driver_name": "Driver"})
    with col2:
        st.subheader("🥇 Driver Podium Rate (%)")
        st.caption("Minimum 20 result-entry starts.")
        data = drivers.loc[drivers["starts"].ge(20)].copy()
        data["podium_pct"] = (100 * data["podium_rate"]).round(1)
        data = data.nlargest(top_n, "podium_pct").sort_values("podium_pct")
        rank_bar(data, "podium_pct", "driver_name", "Oranges",
                 labels={"podium_pct": "Podium rate (%)", "driver_name": "Driver"},
                 hover=["starts", "total_podiums"])

    st.subheader("📈 Season Points Trend")
    options = sorted(drivers["driver_name"].tolist())
    defaults = drivers.sort_values(["total_wins", "total_points"], ascending=False)["driver_name"].head(5).tolist()
    selected = st.multiselect("Select drivers to compare", options, default=defaults, key="trend_drivers")
    if selected:
        trend = aggregate_results(filtered.loc[filtered["driver_name"].isin(selected)], "driver", by_year=True)
        points_trend(trend, "driver_name")
    else:
        st.info("Select at least one driver to see the trend chart.")


def render_constructors(filtered, teams):
    st.header("Constructor Performance Analysis")
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("🏆 Constructor Wins")
        data = teams.loc[teams["total_wins"].gt(0)].nlargest(12, "total_wins").sort_values("total_wins")
        rank_bar(data, "total_wins", "constructor_name", "Blues", height=450,
                 labels={"total_wins": "GP wins", "constructor_name": "Constructor"})
    with col2:
        st.subheader("⚙️ Constructor DNF Rate (%)")
        st.caption("Retirement statuses / inferred result-entry starts; minimum 30 starts. Non-starts are excluded; sanctions and ambiguous unclassified outcomes are not counted as retirements.")
        data = teams.loc[teams["starts"].ge(30)].copy()
        data["dnf_pct"] = (100 * data["dnf_rate"]).round(1)
        data = data.nsmallest(12, "dnf_pct")
        rank_bar(data, "dnf_pct", "constructor_name", "RdYlGn_r", height=450,
                 hover=["starts", "total_dnf"],
                 labels={"dnf_pct": "DNF rate (%)", "constructor_name": "Constructor"})

    st.subheader("📈 Constructor Points by Season")
    st.caption("Sum of GP result points credited to drivers, not official constructor championship standings; sprint points and historical championship adjustments are excluded.")
    points_trend(aggregate_results(filtered, "constructor", by_year=True), "constructor_name")


def render_positions(filtered, drivers):
    st.header("Positions Gained Analysis — Net Grid-to-Finish Change")
    st.markdown("> Starting grid minus official classified finishing position. "
                "Positive = net places gained. Requires a positive grid and a finish-status "
                "classified result; pit-lane/unknown grids, non-finishers and unclassified results "
                "are excluded. This is not a count of overtakes or an independent measure of driver skill.")
    col1, col2 = st.columns([2, 1])
    with col1:
        st.subheader("🔼 Average Positions Gained Per Eligible Result")
        min_races = st.slider("Minimum eligible results", 10, 50, 20, key="pg_slider")
        data = drivers.loc[drivers["valid_positions"].ge(min_races)].copy()
        data["avg_pos_gained"] = data["avg_pos_gained"].round(2)
        data = data.nlargest(20, "avg_pos_gained")
        rank_bar(data, "avg_pos_gained", "driver_name", "RdYlGn", horizontal=False,
                 height=450, hover=["valid_positions"],
                 labels={"avg_pos_gained": "Average net change", "driver_name": "Driver"})
    valid = filtered.dropna(subset=["positions_gained"])
    with col2:
        st.subheader("🔎 Single Race Highlights")
        table = valid.nlargest(10, "positions_gained")[
            ["driver_name", "race_name", "year", "grid", "finish_position", "positions_gained"]
        ].rename(columns={"driver_name": "Driver", "race_name": "Race", "year": "Year",
                          "grid": "Start", "finish_position": "Finish", "positions_gained": "Gained"})
        if table.empty:
            st.info("No eligible grid-to-finish results.")
        else:
            st.dataframe(table.reset_index(drop=True), use_container_width=True, height=350)

    st.subheader("🎯 Grid Position vs Finishing Position")
    st.caption("Below the diagonal = net places gained; above = lost. Up to 2,000 eligible results sampled deterministically.")
    if valid.empty:
        st.info("No eligible results in the selected period.")
        return
    sample = valid.sample(min(2000, len(valid)), random_state=42)
    fig = px.scatter(sample, x="grid", y="finish_position", color="constructor_name",
                     opacity=.5, title="Starting Grid vs Finishing Position",
                     labels={"grid": "Grid Position", "finish_position": "Official classified position",
                             "constructor_name": "Constructor"},
                     hover_data=["driver_name", "race_name", "year"])
    last = int(sample[["grid", "finish_position"]].max().max())
    fig.add_shape(type="line", x0=1, y0=1, x1=last, y1=last,
                  line=dict(color="red", width=1.5, dash="dash"))
    chart(fig, 450)


def render_pits(filtered, pits):
    st.header("Pit Stop Strategy Analysis")
    stops = filtered_pit_stops(pits, filtered)
    if stops.empty:
        st.info("No recorded pit stops for these filters. This snapshot covers pit stops from 2011.")
        return
    timing = timing_sample(stops)
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("⚡ Average Recorded Pit-Lane Duration by Constructor")
        st.caption(f"Stop-weighted mean; durations >0 and ≤{PIT_MAX_SECONDS}s. This includes pit-lane traversal, not stationary crew service time.")
        crew = timing.groupby("constructor_name", as_index=False).agg(
            avg_duration=("duration", "mean"), timed_stops=("stop", "size"))
        crew["avg_duration"] = crew["avg_duration"].round(3)
        rank_bar(crew.nsmallest(15, "avg_duration"), "avg_duration", "constructor_name",
                 "RdYlGn_r", horizontal=False, height=420, hover=["timed_stops"],
                 labels={"avg_duration": "Mean duration (s)", "constructor_name": "Constructor"})
    with col2:
        st.subheader("📊 Recorded Stop Count vs Avg Finishing Position")
        st.caption("Finish-status classified results with 1–4 recorded stops; all durations count towards the number of stops. Association is not causation.")
        strategy = filtered.loc[filtered["total_stops"].between(1, 4)].dropna(subset=["finish_position"])
        summary = strategy.groupby("total_stops", as_index=False).agg(
            avg_finish=("finish_position", "mean"), results=("finish_position", "size"))
        summary["avg_finish"] = summary["avg_finish"].round(2)
        if summary.empty:
            st.info("No qualifying finish results with 1–4 recorded stops.")
        else:
            chart(px.bar(summary, x="total_stops", y="avg_finish", color="avg_finish",
                         color_continuous_scale="RdYlGn_r", text="avg_finish", hover_data=["results"],
                         labels={"total_stops": "Recorded stops", "avg_finish": "Avg finish position"}),
                  420, coloraxis_showscale=False)

    st.subheader("⏱️ Pit-Lane Duration Distribution by Year")
    st.caption(f"Same >0 and ≤{PIT_MAX_SECONDS}s duration sample as the constructor chart.")
    if timing.empty:
        st.info("No stops within the displayed timing interval.")
    else:
        chart(px.box(timing, x="year", y="duration",
                     labels={"duration": "Recorded duration (seconds)", "year": "Year"}))


def pretty_value(value, decimals=2):
    if pd.isna(value):
        return "N/A"
    return f"{value:.{decimals}f}".rstrip("0").rstrip(".") if decimals else f"{value:.0f}"


def render_comparison(drivers):
    st.header("⚔️ Driver Comparison")
    eligible = drivers.loc[drivers["starts"].gt(0)].copy()
    if len(eligible) < 2:
        st.info("Select a period and constructors with at least two starters to compare drivers.")
        return
    names = sorted(eligible["driver_name"].tolist())
    a, b = st.columns(2)
    driver1 = a.selectbox("Select Driver 1", names, key="driver1")
    # Exclusion from the options prevents duplicate selections even after filtering.
    driver2 = b.selectbox("Select Driver 2", [name for name in names if name != driver1], key="driver2")
    d1 = eligible.loc[eligible["driver_name"].eq(driver1)].iloc[0]
    d2 = eligible.loc[eligible["driver_name"].eq(driver2)].iloc[0]
    st.subheader(f"🏁 {driver1} vs {driver2}")
    st.caption("Result-entry starts and GP result points only; cards show driver 1 with its difference from driver 2. Avg finish considers finish-status classified results.")
    metrics = [
        ("🏆 Wins", "total_wins", 0, False),
        ("🥇 Podiums", "total_podiums", 0, False),
        ("⚡ Points", "total_points", 2, False),
        ("💥 DNFs", "total_dnf", 0, True),
        ("📍 Avg Finish", "avg_position", 2, True),
        ("⭐ DPI", "DPI", 2, False),
    ]
    for col, (label, field, decimals, lower_better) in zip(st.columns(6), metrics):
        v1, v2 = d1[field], d2[field]
        delta = None if pd.isna(v1) or pd.isna(v2) else float(round(v1-v2, decimals))
        col.metric(label, pretty_value(v1, decimals), delta=delta, delta_color="inverse" if lower_better else "normal")

    st.markdown("## 📡 Radar Chart")
    categories = ["Wins", "Podiums", "Points", "Avg Finish", "DPI"]
    fig = go.Figure()
    for name, driver in [(driver1, d1), (driver2, d2)]:
        values = radar_values(driver, eligible)
        fig.add_trace(go.Scatterpolar(r=values + values[:1], theta=categories + categories[:1],
                                     fill="toself", name=name))
    fig.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 1])), showlegend=True)
    chart(fig, 600)
    st.caption("Wins, podiums and points relative to the filtered cohort maximum; finish = best cohort mean / driver mean; DPI / 100. Missing finish averages are not replaced with zero.")

    st.markdown("## 🏆 Driver Performance Index Rankings")
    st.caption("DPI = 40% win rate + 30% podium rate + 20% clipped points/start ÷ 26 + 10% (1 − retirement rate), scaled to 0–100. Not adjusted for era, car, teammate or sample size; a small sample may rank highly.")
    top = eligible.nlargest(10, "DPI").sort_values("DPI").copy()
    top["DPI"] = top["DPI"].round(2)
    rank_bar(top, "DPI", "driver_name", "Reds", height=500,
             hover=["starts", "distinct_races"], labels={"driver_name": "Driver"})

    st.markdown("### 📊 Head-to-Head Comparison")
    table_fields = [
        ("Distinct GPs", "distinct_races", 0), ("Result-entry starts", "starts", 0),
        ("Wins", "total_wins", 0), ("Podiums", "total_podiums", 0), ("GP points", "total_points", 2),
        ("DNFs", "total_dnf", 0), ("Avg finish", "avg_position", 2),
        ("Valid finishes", "valid_finishes", 0), ("DPI", "DPI", 2),
    ]
    comparison = pd.DataFrame({"Metric": [f[0] for f in table_fields],
                               driver1: [pretty_value(d1[f[1]], f[2]) for f in table_fields],
                               driver2: [pretty_value(d2[f[1]], f[2]) for f in table_fields]})
    st.dataframe(comparison, use_container_width=True, hide_index=True)


def main():
    st.markdown('<p class="main-header">🏎️ Formula 1 Analytics Dashboard</p>', unsafe_allow_html=True)
    st.markdown('<p class="sub-header">Exploring driver performance, constructor dominance, and pit stop strategy</p>', unsafe_allow_html=True)
    st.markdown("---")
    try:
        master, pits = load_data()
    except (DataError, ValueError) as exc:
        st.error(f"Unable to load dashboard data: {exc}. From the repository root run python -m DashBoard.pipeline.")
        return
    if master.empty:
        st.warning("The processed results dataset is empty. Rebuild it from the raw CSVs.")
        return

    with st.sidebar:
        logo_path = ROOT / "Images" / "download.png"
        if logo_path.is_file():
            st.image(str(logo_path), width=150)
        st.header("🔧 Filters")
        year_min, year_max = int(master["year"].min()), int(master["year"].max())
        if year_min == year_max:
            years = (year_min, year_max)
            st.caption(f"Only season {year_min} is available.")
        else:
            years = st.slider("Select Year Range", year_min, year_max,
                              (max(year_min, min(2010, year_max)), year_max), step=1)
        constructors = sorted(master["constructor_name"].unique())
        defaults = [t for t in ["Mercedes", "Red Bull", "Ferrari", "McLaren"] if t in constructors]
        selected = st.multiselect("Select Constructors", constructors, default=defaults,
                                  help="Clear selection to show every constructor.")
        st.caption("Data: historical Ergast-format CSV snapshot; GP results only.")

    filtered = filter_results(master, years, selected)
    drivers = aggregate_results(filtered)
    teams = aggregate_results(filtered, "constructor")
    render_kpis(filtered, drivers)
    st.markdown("---")
    tabs = st.tabs(["🧑‍💼 Driver Analysis", "🏭 Constructor Analysis", "🔄 Positions Gained",
                    "⏱️ Pit Stop Analysis", "⚔️ Driver Comparison"])
    if filtered.empty:
        for tab in tabs:
            with tab:
                st.info("No matching results. Change years or clear constructor selection.")
    else:
        for tab, render, args in zip(
            tabs, [render_drivers, render_constructors, render_positions, render_pits, render_comparison],
            [(filtered, drivers), (filtered, teams), (filtered, drivers), (filtered, pits), (drivers,)]
        ):
            with tab:
                render(*args)
    st.markdown("---")
    st.markdown("Data Source: Ergast-format historical snapshot | Built with Python, Streamlit, Plotly | "
                "[GitHub repository](https://github.com/UtsavThakur0208/F1-Analytics)")


if __name__ == "__main__":
    main()
