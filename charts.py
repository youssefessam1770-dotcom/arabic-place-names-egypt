"""Reusable Plotly chart builders with consistent Egyptian heritage styling."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from utils.gui_config import COLORS, MATCH_STATUS_COLORS


def style_plotly(fig: go.Figure, height: int = 380, title: str = "") -> go.Figure:
    """Apply clean, consistent SaaS dashboard styling to any Plotly figure."""
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=COLORS["nile_dark"], family="Inter, Noto Sans Arabic, sans-serif"), x=0.01),
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Inter, Noto Sans Arabic, sans-serif", color=COLORS["text"], size=12),
        margin=dict(l=18, r=18, t=48 if title else 22, b=36),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
    )
    fig.update_traces(cliponaxis=False, selector=dict(type="bar"))
    fig.update_xaxes(showgrid=False, linecolor=COLORS["border"])
    fig.update_yaxes(gridcolor="#F3F4F6", linecolor=COLORS["border"])
    return fig


def bar_governorates(gov_df: pd.DataFrame, top_n: int = 27, height: int = 410) -> go.Figure:
    data = gov_df[gov_df["governorate"] != "Unknown"].sort_values("place_count", ascending=False).head(top_n).copy()
    fig = px.bar(
        data,
        x="governorate",
        y="place_count",
        color="place_count",
        color_continuous_scale=[[0, "#D9C3A3"], [0.4, "#163B5C"], [1, "#102A43"]],
        labels={"governorate": "Governorate", "place_count": "Published places"},
        hover_data={"share_pct": ":.2f", "wiki_matched_count": True, "osm_linked_count": True},
    )
    fig.update_coloraxes(showscale=False)
    fig.update_xaxes(tickangle=-40)
    return style_plotly(fig, height=height, title="Published places by governorate")


def hbar_arabic_tokens(freq_df: pd.DataFrame, top_n: int = 15, height: int = 440) -> go.Figure:
    data = freq_df.head(top_n).sort_values("count", ascending=True).copy()
    fig = px.bar(
        data,
        x="count",
        y="token",
        orientation="h",
        text="count",
        color_discrete_sequence=[COLORS["nile"]],
        labels={"token": "Arabic name part", "count": "Places containing token"},
        hover_data={"share_pct": ":.2f"},
    )
    fig.update_traces(texttemplate="%{text:,}", textposition="outside")
    fig.update_xaxes(showgrid=True, gridcolor="#F3F4F6")
    fig.update_yaxes(showgrid=False, tickfont=dict(family="Noto Sans Arabic, sans-serif", size=14))
    return style_plotly(fig, height=height, title=f"Top {top_n} recurring Arabic name parts")


def bar_match_outcomes(matches_df: pd.DataFrame, height: int = 360) -> go.Figure:
    col = "candidate_status" if "candidate_status" in matches_df.columns else "match_decision"
    if "is_selected_match" in matches_df.columns:
        selected = matches_df[matches_df["is_selected_match"].astype(str).str.lower().isin({"true", "1"})]
        counts = selected[col].value_counts().reset_index()
        title = "Selected 1:1 Wikipedia ↔ GeoNames matches"
    else:
        best = matches_df[matches_df["candidate_rank"].isin([0, 1])].drop_duplicates(subset=["wiki_source_id"])
        counts = best[col].value_counts().reset_index()
        title = "Wikipedia ↔ GeoNames record linkage outcomes"
    counts.columns = ["match_decision", "count"]
    fig = px.bar(
        counts,
        x="match_decision",
        y="count",
        text="count",
        color="match_decision",
        color_discrete_map=MATCH_STATUS_COLORS,
        labels={"match_decision": "Selected candidate classification", "count": "Wikipedia cities"},
    )
    fig.update_traces(textposition="outside")
    fig.update_layout(showlegend=False)
    return style_plotly(fig, height=height, title=title)


def hist_match_distances(matches_df: pd.DataFrame, threshold_km: float = 5.0, height: int = 360) -> go.Figure:
    best = matches_df[matches_df["candidate_rank"].isin([0, 1])].copy()
    d = pd.to_numeric(best["distance_km"], errors="coerce").dropna()
    fig = go.Figure()
    if len(d) > 0:
        fig.add_trace(
            go.Histogram(
                x=d.clip(upper=50.0),
                nbinsx=min(20, max(8, len(d) // 2)),
                marker_color=COLORS["teal"],
                opacity=0.9,
                name="Matched pairs",
            )
        )
        fig.add_vline(
            x=threshold_km,
            line_dash="dash",
            line_color=COLORS["terracotta"],
            line_width=2.5,
            annotation_text=f"{threshold_km:.0f} km confirmation rule",
            annotation_position="top right",
        )
    fig.update_layout(xaxis_title="Great-circle distance (km, clipped at 50 km)", yaxis_title="Matched city pairs")
    return style_plotly(fig, height=height, title="Distance distribution between matched places")


def bar_source_contribution(gaz_df: pd.DataFrame, height: int = 340) -> go.Figure:
    counts = {
        "GeoNames": int((gaz_df["geonames_source_id"].astype(str).str.strip() != "").sum()),
        "Wikipedia": int((gaz_df["wiki_source_id"].astype(str).str.strip() != "").sum()),
        "OSM Nominatim": int((gaz_df["osm_id"].astype(str).str.strip() != "").sum()),
    }
    sdf = pd.DataFrame({"source": list(counts.keys()), "records": list(counts.values())})
    fig = px.bar(
        sdf,
        x="source",
        y="records",
        text="records",
        color="source",
        color_discrete_map={"GeoNames": COLORS["nile"], "Wikipedia": COLORS["gold"], "OSM Nominatim": COLORS["teal"]},
        labels={"source": "Upstream source", "records": "Linked published places"},
    )
    fig.update_traces(texttemplate="%{text:,}", textposition="outside")
    fig.update_layout(showlegend=False)
    return style_plotly(fig, height=height, title="Places linked to each upstream source (non-exclusive)")
