"""Page 6 — Source Integration & Record Linkage Review."""

from __future__ import annotations

import streamlit as st

from components.charts import bar_match_outcomes, hist_match_distances
from components.sidebar import render_hero
from utils.data_loader import load_gazetteer, load_match_review, load_pipeline_status
from utils.formatting import fmt_float, fmt_int

render_hero(
    "Source Integration & Matching",
    "Inspect Wikipedia ↔ GeoNames ↔ Nominatim record linkage, distance verification (< 5 km), and pending human review queues.",
    arabic_subtitle="دمج المصادر ومطابقة السجلات الجغرافية",
)

match_df = load_match_review()
gaz_df = load_gazetteer()
status = load_pipeline_status()
rc = status.get("row_counts", {})

if match_df.empty:
    st.error("Match review file (`reports/place_match_review.csv`) is missing. Run the offline pipeline first.")
    st.stop()

cand_col = "candidate_status" if "candidate_status" in match_df.columns else "match_decision"
is_sel = (
    match_df["is_selected_match"].astype(str).str.lower().isin({"true", "1"})
    if "is_selected_match" in match_df.columns
    else match_df["candidate_rank"].isin([0, 1])
)
selected_df = match_df.loc[is_sel].copy()
confirmed_cand_cnt = int(match_df[cand_col].isin(["confirmed_candidate", "confirmed_match"]).sum())
selected_geo_cnt = int(selected_df[cand_col].isin(["confirmed_candidate", "confirmed_match"]).sum())
selected_auto_cnt = int(selected_df[cand_col].isin(["auto_accepted_candidate", "auto_accepted"]).sum())
pending_cand_cnt = int((match_df["review_status"] == "pending_human_review").sum())
rej_cand_cnt = int((match_df["review_status"] == "rejected").sum())

m = st.columns(5)
for col, (label, value) in zip(m, [("Selected", len(selected_df)), ("Confirmed", selected_geo_cnt), ("Auto-accepted", selected_auto_cnt), ("Pending review", pending_cand_cnt), ("Rejected", rej_cand_cnt)]):
    col.metric(label, fmt_int(value), border=True)

a, b = st.columns([2, 1])
view = a.segmented_control("Show", ["All", "Selected", "Pending review", "Rejected"], default="All", required=True, key="sm_view")
q = b.text_input("City", key="sm_search", placeholder="Cairo · القاهرة").strip()
mf = match_df
if view == "Selected":
    mf = mf[is_sel]
elif view == "Pending review":
    mf = mf[mf["review_status"] == "pending_human_review"]
elif view == "Rejected":
    mf = mf[mf["review_status"] == "rejected"]
if q:
    mf = mf[mf["wiki_english_name"].fillna("").str.contains(q, case=False, regex=False) | mf["wiki_arabic_name"].fillna("").str.contains(q, regex=False)]

left, right = st.columns([2.4, 1])
left.dataframe(
    mf[["wiki_english_name", "geonames_english_name", "name_similarity", "distance_km", "same_governorate", "selection_status"]],
    hide_index=True, width="stretch", height=430, alt="Candidate pairs",
    column_config={"wiki_english_name": "Source place", "geonames_english_name": "Candidate",
                   "name_similarity": st.column_config.ProgressColumn("Similarity", min_value=0, max_value=100, format="%.0f"),
                   "distance_km": st.column_config.NumberColumn("km", format="%.2f"),
                   "same_governorate": st.column_config.CheckboxColumn("Same gov."), "selection_status": "Status"})
left.download_button("Export CSV", mf.to_csv(index=False).encode("utf-8-sig"), "place_match_review_filtered.csv", "text/csv", icon=":material/download:")
with right.container(border=True):
    if mf.empty:
        st.caption("No candidates match.")
    else:
        i = st.selectbox("Pair", list(mf.index), format_func=lambda k: f"{mf.at[k, 'wiki_english_name']} → {mf.at[k, 'geonames_english_name']}", key="sm_pair")
        r = mf.loc[i]
        st.markdown(f"### {r['wiki_arabic_name']}\n{r['geonames_arabic_name']}")
        st.markdown(f"**{str(r['selection_status']).replace('_', ' ')}**")
        with st.expander("Why"):
            st.write(r["selection_reason"] if isinstance(r["selection_reason"], str) and r["selection_reason"] else r["review_status"])
with st.expander("Charts"):
    x, y = st.columns(2)
    x.plotly_chart(bar_match_outcomes(match_df, height=320), width="stretch")
    y.plotly_chart(hist_match_distances(match_df, threshold_km=5.0, height=320), width="stretch")
