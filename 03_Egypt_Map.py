"""Page 3 — Interactive Geographic Map of Egypt."""

from __future__ import annotations

import math

import pandas as pd
import plotly.express as px
import streamlit as st

from components.sidebar import render_hero
from components.egypt_map import bounds, egypt_figure
from components.filters import filter_gazetteer
from utils.data_loader import load_alternate_names
from utils.geo_search import ARABIC, resolve_governorate
from utils.data_loader import load_gazetteer
from utils.formatting import fmt_float, fmt_int
from utils.gui_config import COLORS, MATCH_STATUS_COLORS

render_hero(
    "Interactive Egypt Map",
    "Explore real WGS84 coordinates across the Nile Delta, Nile Valley, Red Sea, Mediterranean coast, and Sinai.",
    arabic_subtitle="الخريطة التفاعلية لمواقع جمهورية مصر العربية",
)

gaz_df = load_gazetteer()
if gaz_df.empty:
    st.error("Gazetteer dataset is missing. Run the offline pipeline first.")
    st.stop()

# Filter strictly to real non-null coordinates (never invent coordinates)
map_source = gaz_df.dropna(subset=["latitude", "longitude"]).copy()

main, rail = st.columns([2.8, 1])
with rail:
    q = st.text_input("Find a place or governorate", key="map_q", placeholder="Cairo · القاهرة").strip()
    sel_govs = st.multiselect("Governorate", sorted(map_source["governorate"].unique()), format_func=lambda g: "Unassigned" if g == "Unknown" else g, key="map_govs")
    codes = st.multiselect("Feature type", sorted(map_source["feature_code"].astype(str).unique()), key="map_feature", help="GeoNames feature code, e.g. PPL = populated place")
    sel_statuses = st.multiselect("Match status", sorted(map_source["match_status"].unique()), key="map_status")

alt_df = load_alternate_names()
gov = resolve_governorate(q) if q else None
f = map_source
if gov:
    f = f[f["governorate"] == gov]
elif q:
    f = filter_gazetteer(f, search_text=q, alt_df=alt_df)
for col, chosen in (("governorate", sel_govs), ("feature_code", codes), ("match_status", sel_statuses)):
    if chosen:
        f = f[f[col].astype(str).isin(chosen)]
f = f.sort_values(["source_count", "population"], ascending=False, na_position="last")
focus = gov or (sel_govs[0] if len(sel_govs) == 1 and sel_govs[0] != "Unknown" else None)

with main:
    a, b, c = st.columns([1, 1, 1], vertical_alignment="center")
    offline = a.toggle("Offline view", value=True, key="map_offline", help="Built-in governorate boundaries, no internet needed. Turn off for the street map.")
    cluster = b.toggle("Cluster markers", value=True, key="map_cluster", disabled=offline)
    c.markdown(f"**{fmt_int(len(f))}** places")
    if f.empty:
        st.info("No places match. Try another spelling, or clear a filter. Search covers this dataset only.")
        st.stop()
    if gov:
        st.success(f"{gov} · {ARABIC[gov]} governorate: {fmt_int(len(f))} places")
    if offline:
        fig = egypt_figure(f, focus)
    else:
        x0, x1, y0, y1 = bounds(focus)
        fig = px.scatter_map(f, lat="latitude", lon="longitude", color="match_status", color_discrete_map=MATCH_STATUS_COLORS,
                             hover_name="english_name", hover_data={"arabic_name": True, "match_status": False},
                             zoom=4.8 if not focus else max(5.5, min(10.0, 8.2 - math.log2(max(x1 - x0, y1 - y0)))),
                             center={"lat": (y0 + y1) / 2, "lon": (x0 + x1) / 2}, map_style="carto-voyager", height=640)
        fig.update_traces(marker=dict(size=8))
        if cluster:
            fig.update_traces(cluster=dict(enabled=True))
        fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), legend=dict(title="", orientation="h", y=1.02, x=0))
    st.plotly_chart(fig, width="stretch", key="map_chart", alt="Published places plotted by coordinates")

with rail.container(border=True):
    top = f.head(200)
    i = st.selectbox("Selected place", list(top.index), format_func=lambda k: top.at[k, "english_name"], key="map_inspect_pick")
    r = top.loc[i]
    st.markdown(f"### {r['arabic_name'] or '—'}\n**{r['english_name']}**")
    st.caption(f"{'Unassigned' if r['governorate'] == 'Unknown' else r['governorate']}  \n{r['latitude']:.5f}, {r['longitude']:.5f}  \nSources: {r['sources']}")
