"""Run the actual Streamlit entry point, not a mock dashboard."""
from streamlit.testing.v1 import AppTest
from DashBoard.analytics import ROOT

EXPECTED = ["🧑‍💼 Driver Analysis", "🏭 Constructor Analysis", "🔄 Positions Gained",
            "⏱️ Pit Stop Analysis", "⚔️ Driver Comparison"]


def app():
    return AppTest.from_file(str(ROOT / "DashBoard" / "streamlit_app.py"), default_timeout=45).run()


def check(at):
    assert not at.exception
    assert [tab.label for tab in at.tabs] == EXPECTED


def test_default_and_modern_filters():
    at = app()
    check(at)
    assert len(at.metric) == 10  # 4 top KPIs + 6 comparison cards
    assert len(at.selectbox) == 2
    assert at.selectbox[0].value != at.selectbox[1].value
    next(widget for widget in at.slider if widget.label == "Select Year Range").set_value((2024, 2024))
    next(widget for widget in at.multiselect if widget.label == "Select Constructors").set_value(["Red Bull"])
    at.run()
    check(at)
    assert set(at.selectbox[0].options) == {"Max Verstappen", "Sergio Pérez"}
    assert at.metric[0].value == "24"
    assert at.metric[1].value == "2"
    assert at.metric[2].value == "1"
    assert at.metric[3].value == "Max Verstappen"
    at.selectbox[0].set_value("Sergio Pérez").run()
    check(at)
    assert at.selectbox[1].value == "Max Verstappen"


def test_historical_no_pits_and_empty_filters():
    at = app()
    next(widget for widget in at.slider if widget.label == "Select Year Range").set_value((1950, 1950))
    next(widget for widget in at.multiselect if widget.label == "Select Constructors").set_value([])
    at.run()
    check(at)
    assert any("No recorded pit stops" in info.value for info in at.info)
    next(widget for widget in at.slider if widget.label == "Select Year Range").set_value((2024, 2024))
    next(widget for widget in at.multiselect if widget.label == "Select Constructors").set_value(["Alfa Romeo"])
    at.run()
    check(at)
    assert at.metric[0].value == "0"
    assert len(at.selectbox) == 0
    assert any("No matching results" in info.value for info in at.info)


def test_single_driver_filter_is_graceful():
    from DashBoard.analytics import load_dashboard_data, aggregate_results
    master, _ = load_dashboard_data()
    counts = master.loc[master.did_start.eq(1)].groupby(["year", "constructor_name"]).driverId.nunique()
    year, constructor = counts[counts.eq(1)].index[0]
    at = app()
    next(widget for widget in at.slider if widget.label == "Select Year Range").set_value((int(year), int(year)))
    next(widget for widget in at.multiselect if widget.label == "Select Constructors").set_value([constructor])
    at.run()
    check(at)
    assert any("at least two starters" in info.value for info in at.info)
