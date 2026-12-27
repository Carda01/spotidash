from collections.abc import Collection
from html import escape
from math import cos, hypot, sin, sqrt, tau
from random import Random
from textwrap import TextWrapper

import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, State, dcc, html
from plotly.colors import sample_colorscale

from components.chart_theme import CHART_ACCENT_LINE, CHART_INK, CHART_TEMPLATE
from reader import explode_genres


VIEWS = {"song": "songs", "genre": "genres", "artist": "artists"}
BUBBLE_COLORS = [[0, "#ccf3d7"], [0.68, "#78e5a2"], [1, "#16a75a"]]
CIRCLE_POINTS = [(cos(tau * i / 80), sin(tau * i / 80)) for i in range(80)]
# Plotly closes the fill automatically. Repeat the first point to close the outline.
CIRCLE_POINTS.append(CIRCLE_POINTS[0])

BubblePositions = dict[int, tuple[float, float, float]]
BubbleBounds = tuple[float, float, float, float]


def top_listening_time(data: pd.DataFrame, view: str) -> pd.DataFrame:
    if view == "song":
        group_columns = ["track_name", "artist_name"]
    elif view == "artist":
        group_columns = ["artist_name"]
    elif "genres" in data.columns:
        group_columns = ["genre_item"]
        data = explode_genres(data).reset_index(names="play")
        data = data.drop_duplicates(["play", "genre_item"])
    else:
        group_columns = ["genre"]

    entries = data.loc[:, [*group_columns, "ms_played"]].copy()
    for column in group_columns:
        entries[column] = entries[column].astype("string").str.strip().replace("", pd.NA)

    return (
        entries.groupby(group_columns, as_index=False)["ms_played"]
        .sum()
        .nlargest(10, "ms_played")
        .reset_index(drop=True)
    )


def pack_bubbles(radii: list[float], view: str) -> dict[int, tuple[float, float]]:
    random = Random(view)
    order = list(range(len(radii)))
    random.shuffle(order)
    positions = {order[0]: (0.0, 0.0)}
    gap = 0.10

    for index in order[1:]:
        radius = radii[index]
        offset = random.uniform(0, tau)
        angles = [0.0, *(offset + tau * i / 32 for i in range(32))]
        candidates = []
        for placed, (x, y) in positions.items():
            distance = radius + radii[placed] + gap
            candidates.extend(
                (x + distance * cos(angle), y + distance * sin(angle)) for angle in angles
            )
        available = (
            (x, y)
            for x, y in candidates
            if all(
                hypot(x - px, y - py) >= radius + radii[placed] + gap - 1e-9
                for placed, (px, py) in positions.items()
            )
        )
        positions[index] = min(available, key=lambda point: hypot(point[0] / 1.45, point[1]))

    return positions


def bubble_positions(ranking: pd.DataFrame, view: str, duration_scale: float | None = None) -> BubblePositions:
    if ranking.empty:
        return {}

    durations = ranking["ms_played"].tolist()
    longest = max(durations) if duration_scale is None else duration_scale
    radii = [sqrt(duration / longest) for duration in durations]
    return {index: (x, y, radii[index]) for index, (x, y) in pack_bubbles(radii, view).items()}


def bubble_bounds(positions: Collection[tuple[float, float, float]]) -> BubbleBounds:
    return (
        min(x - radius for x, _, radius in positions),
        max(x + radius for x, _, radius in positions),
        min(y - radius for _, y, radius in positions),
        max(y + radius for _, y, radius in positions),
    )


def bubble_chart(
    ranking: pd.DataFrame,
    view: str,
    *,
    positions: BubblePositions | None = None,
    bounds: BubbleBounds | None = None,
    color_max: float | None = None,
) -> go.Figure:
    figure = go.Figure()
    figure.update_layout(
        template=CHART_TEMPLATE,
        margin=dict(l=12, r=12, t=12, b=16),
        showlegend=False,
        xaxis=dict(visible=False, fixedrange=True, constrain="domain"),
        yaxis=dict(visible=False, fixedrange=True, constrain="domain", scaleanchor="x"),
    )

    if ranking.empty:
        figure.add_annotation(
            text="No listening time is available for this view.",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
        )
        return figure

    labels = ranking.iloc[:, 0].tolist()
    durations = ranking["ms_played"].tolist()
    if color_max is None:
        color_max = max(durations)
    if positions is None:
        positions = bubble_positions(ranking, view)
    left, right, bottom, top = bounds if bounds is not None else bubble_bounds(positions.values())
    figure.update_xaxes(range=[left - 0.15, right + 0.15])
    figure.update_yaxes(range=[bottom - 0.15, top + 0.15])

    # Estimate room for a centered label at the chart's usual desktop height.
    units_to_pixels = 350 / (top - bottom + 0.3)
    for index, (x, y, radius) in positions.items():
        label = labels[index]
        identity = [view, label]
        duration = durations[index]
        shade = min(duration / color_max, 1)
        center_color, edge_color = sample_colorscale(BUBBLE_COLORS, [0.9 * shade, shade])
        details = f"{duration / 3_600_000:,.2f} hours"
        if view == "song":
            artist = ranking.at[index, "artist_name"]
            identity.append(artist)
            details = f"{artist} · {details}"
        label_width = int(radius * units_to_pixels * 1.6 / 7)
        figure.add_trace(
            go.Scatter(
                x=[x + radius * dx for dx, _ in CIRCLE_POINTS],
                y=[y + radius * dy for _, dy in CIRCLE_POINTS],
                mode="lines",
                fill="toself",
                fillcolor=edge_color,
                fillgradient=dict(
                    type="radial",
                    colorscale=[[0, center_color], [1, edge_color]],
                ),
                line=dict(color=CHART_ACCENT_LINE, width=1, simplify=False),
                hoveron="fills",
                hoverinfo="none",
                meta=dict(
                    title=label,
                    details=details,
                    identity=identity,
                    annotation=len(figure.layout.annotations) if label_width >= 4 else None,
                ),
            )
        )
        if label_width >= 4:
            words = [
                word if len(word) <= label_width else f"{word[:label_width - 1]}…"
                for word in label.split()
            ]
            lines = TextWrapper(
                width=label_width,
                max_lines=3 if label_width >= 11 else 2,
                placeholder="…",
                break_long_words=False,
                break_on_hyphens=False,
            ).wrap(" ".join(words))
            figure.add_annotation(
                x=x,
                y=y,
                text="<br>".join(escape(line) for line in lines),
                showarrow=False,
                captureevents=False,
                font=dict(color=CHART_INK, size=13, weight=650),
            )

    return figure


def top_listening_card(app: Dash, initial_ranking: pd.DataFrame) -> html.Section:
    app.clientside_callback(
        """
        function (hover, figure) {
            const curve = hover?.points?.[0]?.curveNumber;
            const info = figure?.data?.[curve]?.meta;
            return info ? [info.title, info.details] : ["", ""];
        }
        """,
        Output("bubble-hover-title", "children"),
        Output("bubble-hover-details", "children"),
        Input("top-listening-chart", "hoverData"),
        State("top-listening-chart", "figure"),
    )

    return html.Section(
        [
            html.Header(
                [
                    html.H2("My Top 10 songs", id="ranking-title"),
                    html.Fieldset(
                        [
                            html.Legend("Group by", className="visually-hidden"),
                            dcc.RadioItems(
                                id="ranking-view",
                                options=[
                                    {"label": view.title(), "value": view}
                                    for view in VIEWS
                                ],
                                value="song",
                                inline=True,
                                className="view-options liquid-glass",
                            ),
                        ],
                        className="view-filter",
                    ),
                ],
                className="chart-heading ranking-heading",
            ),
            html.Div(
                dcc.Graph(
                    id="top-listening-chart",
                    figure=bubble_chart(initial_ranking, "song"),
                    config={"displayModeBar": False},
                    responsive=True,
                    clear_on_unhover=True,
                ),
                className="bubble-chart",
            ),
            html.Div(
                html.Div(
                    [html.Strong(id="bubble-hover-title"), html.Span(id="bubble-hover-details")],
                    className="bubble-hover-card",
                ),
                className="bubble-hover-slot",
            ),
            html.P(id="genre-note", className="chart-note genre-note"),
        ],
        className="chart-card",
        **{"aria-labelledby": "ranking-title"},
    )
