"""Offline Egypt map drawn from bundled governorate boundaries (no tiles, no network)."""
import json
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

GEOJSON = Path(__file__).parents[1] / "assets" / "egypt_governorates.geojson"


@st.cache_data
def load_shapes() -> dict:
    out = {}
    for f in json.loads(GEOJSON.read_text())["features"]:
        out[f["properties"]["governorate"]] = [p[0] for p in f["geometry"]["coordinates"]]
    return out


def bounds(gov: str | None = None) -> tuple[float, float, float, float]:
    shapes = load_shapes()
    pts = [p for g, rings in shapes.items() if gov in (None, g) for r in rings for p in r]
    xs, ys = zip(*pts)
    return min(xs), max(xs), min(ys), max(ys)


def egypt_figure(places, selected: str | None = None, height: int = 640) -> go.Figure:
    fig = go.Figure()
    for gov, rings in load_shapes().items():
        xs, ys = [], []
        for r in rings:
            xs += [p[0] for p in r] + [None]
            ys += [p[1] for p in r] + [None]
        fig.add_scatter(x=xs, y=ys, mode="lines", fill="toself", name=gov, hoverinfo="name", showlegend=False,
                        fillcolor="#E9CF8F" if gov == selected else "#F6EBD1", line=dict(color="#8A6A2E", width=1))
    fig.add_scatter(x=places["longitude"], y=places["latitude"], mode="markers", name="Places", showlegend=False,
                    marker=dict(size=7 if selected else 4, color="#102A43", opacity=0.75),
                    customdata=places[["english_name", "arabic_name"]],
                    hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]}<extra></extra>")
    x0, x1, y0, y1 = bounds(selected)
    pad = max(x1 - x0, y1 - y0) * 0.04
    fig.update_xaxes(range=[x0 - pad, x1 + pad], visible=False, constrain="domain")
    fig.update_yaxes(range=[y0 - pad, y1 + pad], visible=False, scaleanchor="x", scaleratio=1.12)
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=0, b=0), plot_bgcolor="#EAF1F6", hoverlabel=dict(bgcolor="#fff"))
    return fig
