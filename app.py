import streamlit as st

from tracker import db
from ui import open_tab, settings_tab, stats_tab, trips_tab

st.set_page_config(page_title="WalkTracker", page_icon="🥾", layout="wide")

db.ensure_db()

settings = db.load_settings()

tab_open, tab_trips, tab_stats, tab_settings = st.tabs(
    ["Open GPX", "Trips", "Stats", "Settings"]
)

with tab_open:
    open_tab.render(settings)
with tab_trips:
    trips_tab.render(settings)
with tab_stats:
    stats_tab.render(settings)
with tab_settings:
    settings_tab.render(settings)
