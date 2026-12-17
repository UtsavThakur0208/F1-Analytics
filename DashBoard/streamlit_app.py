# ============================================================
# STREAMLIT APP: Formula 1 Analytics Dashboard
# ============================================================

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import os
BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.abspath(__file__)
    )
)
# ── PAGE CONFIGURATION ────────────────────────────────────────

st.set_page_config(
    page_title="F1 Analytics Dashboard",
    page_icon="🏎️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ── CUSTOM CSS ────────────────────────────────────────────────

st.markdown("""
    <style>
    .main-header {
        font-size: 2.5rem;
        font-weight: 700;
        color: #E10600;
        text-align: center;
        padding: 10px 0;
    }
    .sub-header {
        font-size: 1.1rem;
        color: #666;
        text-align: center;
        margin-bottom: 20px;
    }
    </style>
""", unsafe_allow_html=True)


# ── DATA LOADING ──────────────────────────────────────────────

@st.cache_data
def load_data():
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    DATA_DIR = os.path.join(BASE_DIR, "Data", "Processed")

    master            = pd.read_csv(os.path.join(DATA_DIR, "processedmaster_df.csv"))
    driver_stats      = pd.read_csv(os.path.join(DATA_DIR, "processeddriver_season_stats.csv"))
    constructor_stats = pd.read_csv(os.path.join(DATA_DIR, "processedconstructor_season_stats.csv"))
    pit_agg           = pd.read_csv(os.path.join(DATA_DIR, "processedpit_agg.csv"))
    pit_stops         = pd.read_csv(os.path.join(DATA_DIR, "processedpit_stops_clean.csv"))

    return master, driver_stats, constructor_stats, pit_agg, pit_stops


master, driver_stats, constructor_stats, pit_agg, pit_stops = load_data()


# Official position is missing for non-classified results; positionOrder only sorts rows.
master["is_winner"] = master["position"].eq(1).astype(int)
master["podium_finish"] = master["position"].between(1, 3).astype(int)
status_lookup = pd.read_csv(os.path.join(BASE_DIR, "Data", "Raw", "status.csv")).set_index("statusId")["status"]
master["status_name"] = master["statusId"].map(status_lookup)
master["started"] = master["status_name"].notna() & ~master["status_name"].isin(
    ["Did not qualify", "Did not prequalify", "Did not start", "Not restarted", "Withdrawn",
     "Withdrew", "Excluded", "Disqualified", "107% Rule", "Injured", "Illness", "Safety concerns"]
)
master["running_finish"] = master["status_name"].str.fullmatch(r"Finished|\+\d+ Laps?", na=False)
master["did_not_finish"] = master["started"] & ~master["running_finish"]
master["positions_gained"] = (master["grid"] - master["position"]).where(
    master["grid"].gt(0) & master["running_finish"] & master["position"].notna()
)
# ── HEADER ────────────────────────────────────────────────────

st.markdown('<p class="main-header">🏎️ Formula 1 Analytics Dashboard</p>',
            unsafe_allow_html=True)
st.markdown('<p class="sub-header">Exploring driver performance, constructor dominance, and pit stop strategy</p>',
            unsafe_allow_html=True)
st.markdown("---")


# ── SIDEBAR FILTERS ───────────────────────────────────────────

with st.sidebar:

    logo_path = os.path.join(
        BASE_DIR,
        "Images",
        "download.png"
    )

    st.image(logo_path, width=150)

    st.header("🔧 Filters")

    year_min, year_max = int(master["year"].min()), int(master["year"].max())
    year_range = st.slider("Select Year Range", year_min, year_max, (max(2010, year_min), year_max), key="years")
    known_teams = sorted(master["constructor_name"].dropna().unique())
    selected_constructors = st.multiselect(
        "Constructors for points trend", known_teams,
        default=[t for t in ["Mercedes", "Red Bull", "Ferrari", "McLaren"] if t in known_teams],
    )
    st.caption(f"Race data: {year_min}–{year_max} | Ergast dataset")
    st.caption("The year filter applies to every tab. The constructor selector applies to the points trend only.")
st.markdown("---")

# ── APPLY FILTERS ─────────────────────────────────────────────

filtered = master[
    (master['year'] >= year_range[0]) &
    (master['year'] <= year_range[1])
].copy()

# ── KPI CARDS ─────────────────────────────────────────────────

st.subheader("📈 Key Metrics for Selected Period")

kpi1, kpi2, kpi3, kpi4 = st.columns(4)

with kpi1:
    total_races = filtered['raceId'].nunique()
    st.metric(label="🏁 Total Races", value=f"{total_races:,}")

with kpi2:
    total_drivers = filtered['driver_name'].nunique()
    st.metric(label="👤 Unique Drivers", value=f"{total_drivers:,}")

with kpi3:
    total_constructors = filtered['constructor_name'].nunique()
    st.metric(label="🏭 Constructors", value=f"{total_constructors:,}")

with kpi4:
    wins = (
        filtered[filtered['is_winner'] == 1]
        .groupby('driver_name')['is_winner']
        .sum()
    )

    top_driver = wins.idxmax() if not wins.empty else "N/A"

    st.metric(
        label="🏆 Most Wins",
        value=top_driver
    )
st.markdown("---")


# ── TABS ──────────────────────────────────────────────────────

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "🧑‍💼 Driver Analysis",
    "🏭 Constructor Analysis",
    "🔄 Positions Gained",
    "⏱️ Pit Stop Analysis",
    "⚔️ Driver Comparison"
])


# ════════════════════════════════════════════════════════════════
# TAB 1: DRIVER ANALYSIS
# ════════════════════════════════════════════════════════════════

with tab1:
    st.header("Driver Performance Analysis")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("🏆 Top Race Winners")
        top_n = st.slider("Show top N drivers", 5, 20, 10, key="winner_slider")

        # Bug 3 fixed: sum is_winner, not position
        wins_data = (
            filtered[filtered['is_winner'] == 1]
            .groupby('driver_name')['is_winner']
            .sum()
            .sort_values(ascending=True)
            .tail(top_n)
            .reset_index()
        )
        wins_data.columns = ['Driver', 'Wins']

        fig_wins = px.bar(
            wins_data, x='Wins', y='Driver',
            orientation='h',
            color='Wins',
            color_continuous_scale='Reds',
            text='Wins'
        )
        fig_wins.update_layout(
            plot_bgcolor='white', height=400,
            coloraxis_showscale=False,
            margin=dict(l=0, r=0, t=30, b=0)
        )
        fig_wins.update_traces(textposition='outside')
        st.plotly_chart(fig_wins, use_container_width=True)

    with col2:
        st.subheader("🥇 Driver Podium Rate (%)")

        podium_data = (
            filtered.groupby('driver_name')
            .agg(
                races   = ('resultId', 'count'),
                podiums = ('podium_finish', 'sum')
            )
            .reset_index()
        )
        podium_data = podium_data[podium_data['races'] >= 20]
        podium_data['podium_rate'] = (
            podium_data['podiums'] / podium_data['races'] * 100
        ).round(1)
        podium_data = podium_data.sort_values('podium_rate', ascending=True).tail(top_n)

        fig_podium = px.bar(
            podium_data, x='podium_rate', y='driver_name',
            orientation='h',
            color='podium_rate',
            color_continuous_scale='Oranges',
            text='podium_rate',
            labels={'podium_rate': 'Podium Rate (%)', 'driver_name': 'Driver'}
        )
        fig_podium.update_layout(
            plot_bgcolor='white', height=400,
            coloraxis_showscale=False,
            margin=dict(l=0, r=0, t=30, b=0)
        )
        fig_podium.update_traces(textposition='outside')
        st.plotly_chart(fig_podium, use_container_width=True)

    # ── Points Trend ─────────────────────────────────────────
    st.subheader("📈 Season Points Trend")

    all_drivers = sorted(filtered['driver_name'].dropna().unique().tolist())

    top5_default = (
        filtered[filtered['is_winner'] == 1]
        .groupby('driver_name')['is_winner']
        .sum()
        .nlargest(5)
        .index.tolist()
    )
    valid_top5 = [d for d in top5_default if d in all_drivers]

    selected_drivers = st.multiselect(
        "Select drivers to compare",
        options=all_drivers,
        default=valid_top5[:5]
    )

    if selected_drivers:
        driver_season = driver_stats[
            (driver_stats['driver_name'].isin(selected_drivers)) &
            (driver_stats['year'] >= year_range[0]) &
            (driver_stats['year'] <= year_range[1])
        ]
        fig_trend = px.line(
            driver_season,
            x='year', y='total_points',
            color='driver_name', markers=True,
            title='Season Points by Driver',
            labels={'total_points': 'Points', 'year': 'Year', 'driver_name': 'Driver'}
        )
        fig_trend.update_layout(plot_bgcolor='white', height=400)
        st.plotly_chart(fig_trend, use_container_width=True)
    else:
        st.info("Select at least one driver above to see the trend chart.")


# ════════════════════════════════════════════════════════════════
# TAB 2: CONSTRUCTOR ANALYSIS
# ════════════════════════════════════════════════════════════════

with tab2:
    st.header("Constructor Performance Analysis")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("🏆 Constructor Wins")

        constr_wins = (
            filtered[filtered['is_winner'] == 1]
            .groupby('constructor_name')['is_winner']
            .sum()
            .sort_values(ascending=True)
            .tail(12)
            .reset_index()
        )
        constr_wins.columns = ['Constructor', 'Wins']

        fig_cw = px.bar(
            constr_wins, x='Wins', y='Constructor',
            orientation='h', color='Wins',
            color_continuous_scale='Blues', text='Wins'
        )
        fig_cw.update_layout(
            plot_bgcolor='white', height=450, coloraxis_showscale=False
        )
        fig_cw.update_traces(textposition='outside')
        st.plotly_chart(fig_cw, use_container_width=True)

    with col2:
        st.subheader("⚙️ Constructor DNF Rate (%)")
        st.caption("Among recorded starters; a finish includes drivers running one or more laps down.")

        dnf_data = (
            filtered.loc[filtered['started']].groupby('constructor_name')
            .agg(
                total_starts = ('resultId', 'count'),
                total_dnf    = ('did_not_finish', 'sum')
            )
            .reset_index()
        )
        dnf_data = dnf_data[dnf_data['total_starts'] >= 30]
        dnf_data['dnf_rate'] = (
            dnf_data['total_dnf'] / dnf_data['total_starts'] * 100
        ).round(1)
        dnf_data = dnf_data.sort_values('dnf_rate').head(12)

        fig_dnf = px.bar(
            dnf_data, x='dnf_rate', y='constructor_name',
            orientation='h', color='dnf_rate',
            color_continuous_scale='RdYlGn_r', text='dnf_rate',
            labels={'dnf_rate': 'DNF Rate (%)', 'constructor_name': 'Constructor'}
        )
        fig_dnf.update_layout(
            plot_bgcolor='white', height=450, coloraxis_showscale=False
        )
        st.plotly_chart(fig_dnf, use_container_width=True)

    st.subheader("📈 Constructor Points Race by Season")

    if selected_constructors:
        constr_trend = constructor_stats[
            (constructor_stats['constructor_name'].isin(selected_constructors)) &
            (constructor_stats['year'] >= year_range[0]) &
            (constructor_stats['year'] <= year_range[1])
        ]
        fig_ct = px.line(
            constr_trend,
            x='year', y='total_points',
            color='constructor_name', markers=True,
            labels={'total_points': 'Points', 'constructor_name': 'Team'}
        )
        fig_ct.update_layout(plot_bgcolor='white', height=400)
        st.plotly_chart(fig_ct, use_container_width=True)
    else:
        st.info("Select constructors in the sidebar to compare their points trends.")


# ════════════════════════════════════════════════════════════════
# TAB 3: POSITIONS GAINED
# ════════════════════════════════════════════════════════════════

with tab3:
    st.header("Positions Gained Analysis — Overtaking & Racecraft")

    st.markdown("""
    > **What is this?** Positions Gained = Starting Grid − Finishing Position.
    > A positive number means the driver moved *forward* through the field.
    > Only recorded grid starts and running finishes are included. This is net position change, not a count of overtakes; strategy, car pace and other retirements also matter.
    """)

    col1, col2 = st.columns([2, 1])

    with col1:
        st.subheader("🔼 Average Positions Gained Per Race")

        min_races = st.slider(
            "Minimum races (for statistical reliability)",
            10, 50, 20, key="pg_slider"
        )

        pg_data = (
            filtered.dropna(subset=['positions_gained']).groupby('driver_name')
            .agg(
                avg_gained = ('positions_gained', 'mean'),
                races      = ('resultId', 'count')
            )
            .reset_index()
        )
        pg_data = pg_data[pg_data['races'] >= min_races]
        pg_data['avg_gained'] = pg_data['avg_gained'].round(2)
        pg_data = pg_data.sort_values('avg_gained', ascending=False).head(20)

        fig_pg = px.bar(
            pg_data,
            x='driver_name', y='avg_gained',
            color='avg_gained', color_continuous_scale='RdYlGn',
            text='avg_gained',
            labels={'avg_gained': 'Avg Positions Gained', 'driver_name': 'Driver'}
        )
        fig_pg.update_layout(
            xaxis_tickangle=-45, plot_bgcolor='white',
            height=450, coloraxis_showscale=False
        )
        fig_pg.update_traces(textposition='outside')
        st.plotly_chart(fig_pg, use_container_width=True)

    with col2:
        st.subheader("🔎 Single Race Highlights")

        # Bug 4 fixed: select positions_gained directly, rename to display name
        best_single = (
            filtered[['driver_name', 'race_name', 'year',
                       'grid', 'position', 'positions_gained']]
            .dropna(subset=['positions_gained'])
            .sort_values('positions_gained', ascending=False)
            .head(10)
        )
        best_single = best_single.rename(columns={
            'driver_name':      'Driver',
            'race_name':        'Race',
            'year':             'Year',
            'grid':             'Start',
            'position':        'Finish',
            'positions_gained': '↑ Gained'
        })
        best_single['↑ Gained'] = best_single['↑ Gained'].astype(int)

        st.dataframe(
            best_single.reset_index(drop=True),
            use_container_width=True,
            height=350
        )

    st.subheader("🎯 Grid Position vs Finishing Position")
    st.markdown("Points below the diagonal line indicate positions gained; above means positions lost.")

    eligible = filtered.dropna(subset=["positions_gained"])
    scatter_sample = eligible.sample(min(2000, len(eligible)), random_state=42)
    axis_max = max(22, int(eligible[["grid", "position"]].max().max())) if not eligible.empty else 22

    fig_scatter = px.scatter(
        scatter_sample,
        x='grid', y='position',
        color='constructor_name', opacity=0.5,
        title='Starting Grid vs Finishing Position',
        labels={
            'grid': 'Grid Position',
            'position': 'Finishing Position',
            'constructor_name': 'Constructor'
        },
        hover_data=['driver_name', 'race_name', 'year']
    )
    fig_scatter.add_shape(
        type='line', x0=1, y0=1, x1=axis_max, y1=axis_max,
        line=dict(color='red', width=1.5, dash='dash')
    )
    fig_scatter.add_annotation(
        x=18, y=15, text="No change line",
        showarrow=False, font=dict(color='red', size=10)
    )
    fig_scatter.update_layout(plot_bgcolor='white', height=450)
    st.plotly_chart(fig_scatter, use_container_width=True)


# ════════════════════════════════════════════════════════════════
# TAB 4: PIT STOP ANALYSIS
# ════════════════════════════════════════════════════════════════

with tab4:
    st.header("Pit Stop Strategy Analysis")

    pit_with_year = pd.merge(
        pit_agg,
        master[['raceId', 'driverId', 'year', 'constructor_name',
                'position', 'running_finish', 'driver_name']].drop_duplicates(),
        on=['raceId', 'driverId'],
        how='left'
    )

    pit_filtered = pit_with_year[
        (pit_with_year['year'] >= year_range[0]) &
        (pit_with_year['year'] <= year_range[1])
    ]

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("⚡ Fastest Pit Crews by Constructor")

        crew = (
            pit_filtered.groupby('constructor_name')['avg_stop_time']
            .mean()
            .sort_values()
            .head(15)
            .reset_index()
        )
        crew.columns = ['Constructor', 'Avg Stop Time (s)']
        crew['Avg Stop Time (s)'] = crew['Avg Stop Time (s)'].round(3)

        fig_crew = px.bar(
            crew,
            x='Constructor', y='Avg Stop Time (s)',
            color='Avg Stop Time (s)',
            color_continuous_scale='RdYlGn_r',
            text='Avg Stop Time (s)'
        )
        fig_crew.update_layout(
            xaxis_tickangle=-45, plot_bgcolor='white',
            height=420, coloraxis_showscale=False
        )
        st.plotly_chart(fig_crew, use_container_width=True)

    with col2:
        st.subheader("📊 Stop Count vs Avg Finishing Position")
        st.caption("Running finishes only. This shows an association, not the effect of choosing another stop.")

        stop_strategy = (
            pit_filtered[pit_filtered['total_stops'].between(1, 4) & pit_filtered['running_finish'].eq(True)]
            .groupby('total_stops')['position']
            .agg(['mean', 'count'])
            .reset_index()
        )
        stop_strategy.columns = ['Stops', 'Avg Finish Position', 'Count']
        stop_strategy['Avg Finish Position'] = stop_strategy['Avg Finish Position'].round(2)

        fig_strat = px.bar(
            stop_strategy,
            x='Stops', y='Avg Finish Position',
            color='Avg Finish Position',
            color_continuous_scale='RdYlGn_r',
            text='Avg Finish Position',
            title='Strategy Analysis: Stops vs Finishing Position'
        )
        fig_strat.update_layout(
            plot_bgcolor='white', height=420, coloraxis_showscale=False
        )
        st.plotly_chart(fig_strat, use_container_width=True)

    st.subheader("⏱️ Pit Stop Duration Distribution by Year")

    pit_stops_with_year = pd.merge(
        pit_stops,
        master[['raceId', 'driverId', 'year', 'constructor_name']].drop_duplicates(),
        on=['raceId', 'driverId'],
        how='left'
    )

    pit_year_filtered = pit_stops_with_year[
        (pit_stops_with_year['year'] >= year_range[0]) &
        (pit_stops_with_year['year'] <= year_range[1]) &
        (pit_stops_with_year['duration'].between(2, 60))
    ]

    fig_box = px.box(
        pit_year_filtered,
        x='year', y='duration',
        title='Pit Stop Duration by Year (Shows how pit stops have evolved)',
        labels={'duration': 'Duration (seconds)', 'year': 'Year'}
    )
    fig_box.update_layout(plot_bgcolor='white', height=400)
    st.plotly_chart(fig_box, use_container_width=True)

# ==========================================================
# TAB 5: DRIVER COMPARISON
# ==========================================================

with tab5:
    st.header("Driver Comparison")
    st.caption(f"Selected seasons: {year_range[0]}–{year_range[1]}. Rate and points comparisons across eras need context.")
    starters = filtered.loc[filtered["started"]]
    agg = starters.groupby("driver_name").agg(
        Races=("resultId", "size"),
        Wins=("is_winner", "sum"),
        Podiums=("podium_finish", "sum"),
        Points=("points", "sum"),
        DNFs=("did_not_finish", "sum"),
    )
    agg["Avg Finish"] = starters.loc[starters["running_finish"]].groupby("driver_name")["position"].mean()
    agg["DPI"] = (
        40 * agg["Wins"] / agg["Races"] + 30 * agg["Podiums"] / agg["Races"]
        + 0.2 * agg["Points"] / agg["Races"] - 10 * agg["DNFs"] / agg["Races"]
    )
    st.caption("DPI = 0.4 × win % + 0.3 × podium % + 0.2 × points/start − 0.1 × DNF %. It does not adjust for team or era.")
    drivers = agg.index.to_list()
    if len(drivers) < 2:
        st.info("Select a season range with at least two drivers.")
    else:
        defaults = agg.sort_values(["Wins", "Points"], ascending=False).index[:2]
        one, two = st.columns(2)
        with one:
            first = st.selectbox("Driver 1", drivers, index=drivers.index(defaults[0]), key="driver1")
        other = [name for name in drivers if name != first]
        with two:
            initial = defaults[1] if defaults[1] in other else defaults[0]
            second = st.selectbox("Driver 2", other, index=other.index(initial), key="driver2")
        comparison = agg.loc[[first, second]].T
        st.dataframe(comparison.round(2), use_container_width=True)
        ranked = agg.loc[agg["Races"].ge(10)].nlargest(10, "DPI").reset_index()
        if not ranked.empty:
            chart = px.bar(ranked, x="DPI", y="driver_name", orientation="h",
                           labels={"driver_name": "Driver"}, hover_data=["Races", "Wins", "DNFs"],
                           title="Driver Performance Index (minimum 10 starts)")
            chart.update_yaxes(autorange="reversed")
            st.plotly_chart(chart, use_container_width=True)
        axes = ["Win rate", "Podium rate", "Points/start", "Finish rate"]
        points_max = max(1, (agg["Points"] / agg["Races"]).max())
        radar = go.Figure()
        for name in (first, second):
            d = agg.loc[name]
            vals = [d["Wins"]/d["Races"], d["Podiums"]/d["Races"],
                    d["Points"]/d["Races"]/points_max, 1-d["DNFs"]/d["Races"]]
            radar.add_trace(go.Scatterpolar(r=vals+[vals[0]], theta=axes+[axes[0]],
                                          fill="toself", name=name))
        radar.update_layout(title="Driver rates (points/start relative to the selected-period leader)",
                            polar={"radialaxis": {"range": [0, 1]}})
        st.plotly_chart(radar, use_container_width=True)
