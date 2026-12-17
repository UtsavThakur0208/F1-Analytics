from pathlib import Path
from streamlit.testing.v1 import AppTest
a=AppTest.from_file(str(Path.cwd()/"DashBoard/streamlit_app.py"),default_timeout=60).run()
assert not list(a.exception),[(e.message,e.stack_trace) for e in a.exception]
assert sum("Most Wins" in m.label for m in a.metric)==1
assert len(a.tabs)==5 and len(a.get("plotly_chart"))>=10
assert a.selectbox("driver1").value != a.selectbox("driver2").value
assert a.selectbox("driver1").value not in a.selectbox("driver2").options
a.slider("years").set_value((1950,1950)).run()
assert not list(a.exception),[e.message for e in a.exception]
assert any("1950–1950" in c.value for c in a.caption)
assert a.selectbox("driver1").value != a.selectbox("driver2").value
a.slider("years").set_value((2024,2024)).run()
assert not list(a.exception),[e.message for e in a.exception]
assert any("2024–2024" in c.value for c in a.caption)
assert a.selectbox("driver1").value != a.selectbox("driver2").value
print("AppTest passed: default, 1950, 2024; 5 tabs; no UI exceptions; distinct driver selectors.")
