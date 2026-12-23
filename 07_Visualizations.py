"""Page 7 — Six Mandatory Statistical Figures & Interactive Analytics."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from components.egypt_map import egypt_figure
from components.charts import (
    bar_governorates,
    bar_match_outcomes,
    bar_source_contribution,
    hbar_arabic_tokens,
    hist_match_distances,
    style_plotly,
)
from components.sidebar import render_hero
from utils.data_loader import (
    get_config,
    load_gazetteer,
    load_interim_table,
    load_markdown_report,
    load_match_review,
)
from utils.gui_config import COLORS, MANDATORY_FIGURES

render_hero(
    "Visual Analytics Gallery",
    "Explore interactive Plotly equivalents alongside the six mandatory matplotlib/pandas report figures.",
    arabic_subtitle="الرسوم البيانية الإحصائية والتحليلات التفاعلية",
)

cfg = get_config()
fig_dir = cfg["_paths"]["figures_dir"]
gaz_df = load_gazetteer()
gov_df = load_interim_table("governorate_summary.csv")
freq_df = load_interim_table("name_part_frequencies.csv")
miss_df = load_interim_table("missing_before_after.csv")
match_df = load_match_review()

tabs = st.tabs(["Geography", "Governorates", "Arabic names", "Sources", "Data quality", "Matching", "Report figures"])
with tabs[0]:
    st.plotly_chart(egypt_figure(gaz_df, height=600), width="stretch", alt="Published places on Egypt's governorates")
    st.caption("Each dot is a published place. Boundaries: Natural Earth.")
with tabs[1]:
    st.plotly_chart(bar_governorates(gov_df, top_n=27, height=460), width="stretch", alt="Places per governorate")
    st.caption(f"All {gaz_df['governorate'].nunique()} official governorates account for all {len(gaz_df):,} published records (0 unassigned).")
with tabs[2]:
    st.plotly_chart(hbar_arabic_tokens(freq_df, top_n=15, height=460), width="stretch", alt="Top Arabic name parts")
with tabs[3]:
    st.plotly_chart(bar_source_contribution(gaz_df, height=420), width="stretch", alt="Places per source")
    src_combos = gaz_df["sources"].value_counts()
    combo_str = " · ".join(f"`{k}`: {v:,}" for k, v in src_combos.items())
    st.caption(f"Exclusive source combinations: {combo_str}")
with tabs[4]:
    fig = px.bar(miss_df, y="field", x=["missing_before_pct", "missing_after_pct"], barmode="group", orientation="h", color_discrete_sequence=["#C99A3B", "#102A43"], labels={"value": "Missing %", "variable": "", "field": ""}, height=420)
    st.plotly_chart(fig, width="stretch", alt="Missing share before and after cleaning")
with tabs[5]:
    x, y = st.columns(2)
    x.plotly_chart(bar_match_outcomes(match_df, height=380), width="stretch")
    y.plotly_chart(hist_match_distances(match_df, threshold_km=5.0, height=380), width="stretch")
with tabs[6]:
    cols = st.columns(3)
    for n, (fname, title, desc) in enumerate(MANDATORY_FIGURES):
        fpath = fig_dir / fname
        with cols[n % 3].container(border=True):
            if fpath.exists():
                st.image(str(fpath), width="stretch", alt=desc)
                st.download_button(title, fpath.read_bytes(), fname, "image/png", key=f"dl_{fname}", help=desc, icon=":material/download:")
    with st.expander("Notes"):
        st.markdown(load_markdown_report("visualization_notes.md"))
