import os
from html import escape
from math import cos, hypot, sin, sqrt, tau
from random import Random
from textwrap import TextWrapper

import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, dcc, html

from concert_shortlist import concert_shortlist
from discovery_map import country_discoveries, discovery_choropleth
from listening_ridges import listening_ridgeplot, weekly_listening_share
from monthly_listening import average_monthly_listening, monthly_listening_chart
from reader import explode_genres, load_dataset

VIEWS = {"song": "songs", "genre": "genres", "artist": "artists"}
BUBBLE_COLOR = "#26775e"
CIRCLE_POINTS = [(cos(tau * i / 80), sin(tau * i / 80)) for i in range(80)]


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


def bubble_chart(ranking: pd.DataFrame, view: str) -> go.Figure:
    figure = go.Figure()
    figure.update_layout(
        template="plotly_white",
        margin=dict(l=12, r=12, t=12, b=16),
        font=dict(family="Inter, system-ui, sans-serif", color="#3c4842", size=12),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        hoverlabel=dict(bgcolor="#192a22", font_color="#ffffff", align="left", namelength=-1),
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
    minutes = (ranking["ms_played"] / 60_000).tolist()
    longest = max(minutes)
    radii = [sqrt(duration / longest) for duration in minutes]
    positions = pack_bubbles(radii, view)
    left = min(x - radii[index] for index, (x, _) in positions.items())
    right = max(x + radii[index] for index, (x, _) in positions.items())
    bottom = min(y - radii[index] for index, (_, y) in positions.items())
    top = max(y + radii[index] for index, (_, y) in positions.items())
    figure.update_xaxes(range=[left - 0.15, right + 0.15])
    figure.update_yaxes(range=[bottom - 0.15, top + 0.15])

    # Estimate room for a centered label at the chart's usual desktop height.
    units_to_pixels = 350 / (top - bottom + 0.3)
    for index, (x, y) in positions.items():
        radius = radii[index]
        label = labels[index]
        details = f"<b>{escape(label)}</b>"
        if view == "song":
            details += f"<br>{escape(ranking.at[index, 'artist_name'])}"
        details += f"<br>{minutes[index]:,.1f} minutes"
        figure.add_trace(
            go.Scatter(
                x=[x + radius * dx for dx, _ in CIRCLE_POINTS],
                y=[y + radius * dy for _, dy in CIRCLE_POINTS],
                mode="lines",
                fill="toself",
                fillcolor=BUBBLE_COLOR,
                line=dict(color="#205c4b", width=1),
                hoveron="fills",
                name=details,
                hoverinfo="name",
                hovertemplate=f"{details}<extra></extra>",
            )
        )
        label_width = int(radius * units_to_pixels * 1.6 / 7)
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
                font=dict(color="#ffffff", size=13, weight=650),
            )

    return figure


def plays_in_years(plays: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    ends = plays["ts"]
    starts = ends - pd.to_timedelta(plays["ms_played"], unit="ms")
    overlaps = ends.gt(start) & starts.lt(end)
    ends = ends.loc[overlaps].clip(upper=end)
    starts = starts.loc[overlaps].clip(lower=start)
    return plays.loc[overlaps].assign(ts=ends, ms_played=(ends - starts).dt.total_seconds() * 1000)


def year_selection_text(start_year: int, end_year: int) -> str:
    if end_year == start_year + 1:
        return f"Showing {start_year}"
    return f"Showing {start_year}–{end_year - 1}"


def create_app(data: pd.DataFrame) -> Dash:
    data = data.assign(
        ts=pd.to_datetime(data["ts"], format="mixed", utc=True, errors="coerce").dt.tz_localize(None),
        ms_played=pd.to_numeric(data["ms_played"], errors="coerce"),
    )
    plays = data.loc[data["ts"].notna() & data["ms_played"].gt(0)]
    first, last = data["ts"].min(), data["ts"].max()
    has_timestamps = pd.notna(first)
    first_year, end_year = (first.year, last.year + 1) if has_timestamps else (0, 1)

    def selected_listening(years: list[int]) -> tuple[pd.DataFrame, tuple[pd.Timestamp, pd.Timestamp]]:
        start = pd.Timestamp(year=years[0], month=1, day=1)
        end = pd.Timestamp(year=years[1], month=1, day=1)
        coverage = (max(first, start), min(last, end - pd.Timedelta(days=1)))
        return plays_in_years(plays, start, end), coverage

    initial_years = [first_year, end_year]
    initial_label = "No dated listening history."
    initial_plays, initial_coverage = plays, (first, last)
    if has_timestamps:
        initial_plays, initial_coverage = selected_listening(initial_years)
        initial_label = year_selection_text(*initial_years)

    left_column = html.Div(
        [
            html.Section(
                [
                    html.Header(
                        [
                            html.H2("Top 10 songs", id="ranking-title"),
                            html.P("Bubble area shows total listening time."),
                        ],
                        className="chart-heading",
                    ),
                    html.Div(
                        dcc.Graph(
                            id="top-listening-chart",
                            figure=bubble_chart(top_listening_time(initial_plays, "song"), "song"),
                            config={"displayModeBar": False},
                            responsive=True,
                        ),
                        className="bubble-chart",
                    ),
                    html.Footer(
                        [
                            html.P(id="genre-note", className="genre-note"),
                            html.Fieldset(
                                [
                                    html.Legend("Group by"),
                                    dcc.RadioItems(
                                        id="ranking-view",
                                        options=[
                                            {"label": view.title(), "value": view}
                                            for view in VIEWS
                                        ],
                                        value="song",
                                        inline=True,
                                        className="view-options",
                                    ),
                                ],
                                className="view-filter",
                            ),
                        ],
                        className="chart-footer",
                    ),
                ],
                className="chart-card",
                **{"aria-labelledby": "ranking-title"},
            ),
            html.Section(
                [
                    html.Header(
                        [
                            html.H2("When you listen", id="listening-hours-title"),
                            html.P("Share of each weekday’s listening by hour · Clock time as stored"),
                        ],
                        className="chart-heading",
                    ),
                    html.Div(
                        dcc.Graph(
                            id="listening-hours",
                            figure=listening_ridgeplot(weekly_listening_share(initial_plays)),
                            config={"displayModeBar": False},
                            responsive=True,
                        ),
                        className="ridge-chart",
                    ),
                    html.P(
                        "Time in each hour is estimated from playback end times and durations.",
                        className="chart-note",
                    ),
                ],
                className="chart-card",
                **{"aria-labelledby": "listening-hours-title"},
            ),
            html.Section(
                [
                    html.Header(
                        html.H2("When should I pay for premium", id="monthly-listening-title"),
                        className="chart-heading",
                    ),
                    html.Div(
                        dcc.Graph(
                            id="monthly-listening",
                            figure=monthly_listening_chart(
                                average_monthly_listening(initial_plays, initial_coverage)
                            ),
                            config={"displayModeBar": False},
                            responsive=True,
                        ),
                        className="monthly-chart",
                    ),
                    html.P(
                        "Averages use complete calendar months in the export.",
                        className="chart-note",
                    ),
                ],
                className="chart-card",
                **{"aria-labelledby": "monthly-listening-title"},
            ),
            html.Section(
                [
                    html.Header(
                        [
                            html.H2("Year range", id="year-range-title"),
                            html.P(initial_label, id="year-range-summary", **{"aria-live": "polite"}),
                        ],
                        className="chart-heading year-range-heading",
                    ),
                    html.Div(
                        dcc.RangeSlider(
                            id="year-range",
                            min=first_year,
                            max=end_year,
                            value=initial_years,
                            step=1,
                            marks={year: str(year) for year in range(first_year, end_year + 1)}
                            if has_timestamps else {},
                            allowCross=False,
                            pushable=1,
                            disabled=end_year - first_year == 1,
                            allow_direct_input=False,
                            tooltip={"placement": "top"},
                        ),
                        className="year-range-slider",
                    ),
                    html.P(
                        "Each handle marks January 1 of its year.",
                        className="chart-note",
                    ),
                ],
                className="chart-card",
                **{"aria-labelledby": "year-range-title"},
            ),
        ],
        id="left-column",
    )

    app = Dash(__name__, title="Spotidash · Listening history")
    discovery_card = html.Section(
        [
            html.Header(
                [
                    html.H2("Discovery Map", id="discovery-map-title"),
                    html.P("Where you heard songs for the first time"),
                ],
                className="chart-heading",
            ),
            html.Div(
                dcc.Graph(
                    id="discovery-map",
                    figure=discovery_choropleth(country_discoveries(plays)),
                    config={
                        "topojsonURL": app.get_asset_url("topojson/"),
                        "displayModeBar": True,
                        "modeBarButtonsToRemove": ["toImage", "select2d", "lasso2d"],
                        "showSendToCloud": False,
                        "displaylogo": False,
                    },
                    responsive=True,
                ),
                className="discovery-map",
            ),
            html.P("Based on your full listening history.", className="chart-note"),
        ],
        className="chart-card",
        **{"aria-labelledby": "discovery-map-title"},
    )
    right_column = html.Div(
        [discovery_card, concert_shortlist(app, plays)],
        id="right-column",
    )
    app.layout = html.Main(
        [
            html.Header(
                [
                    html.P("Spotidash", className="app-name"),
                    html.H1("Listening history"),
                ],
                className="page-heading",
            ),
            html.Div(
                [left_column, right_column],
                className="dashboard-columns",
            ),
        ],
        className="dashboard",
    )

    @app.callback(
        Output("top-listening-chart", "figure"),
        Output("ranking-title", "children"),
        Output("genre-note", "children"),
        Input("ranking-view", "value"),
        Input("year-range", "value"),
        prevent_initial_call=True,
    )
    def update_ranking(view: str, years: list[int]) -> tuple[go.Figure, str, str]:
        selected = selected_listening(years)[0] if has_timestamps else plays
        note = ""
        if view == "genre" and "genres" in data.columns:
            note = "A play can count toward more than one genre."
        ranking = top_listening_time(selected, view)
        return bubble_chart(ranking, view), f"Top 10 {VIEWS[view]}", note

    @app.callback(
        Output("listening-hours", "figure"),
        Output("monthly-listening", "figure"),
        Output("year-range-summary", "children"),
        Input("year-range", "value"),
        prevent_initial_call=True,
    )
    def update_listening(years: list[int]) -> tuple[go.Figure, go.Figure, str]:
        selected, coverage = selected_listening(years)
        return (
            listening_ridgeplot(weekly_listening_share(selected)),
            monthly_listening_chart(average_monthly_listening(selected, coverage)),
            year_selection_text(*years),
        )

    return app


if __name__ == "__main__":
    dataset = os.environ.get("SPOTIDASH_DATASET", "dataset_full.csv")
    create_app(load_dataset(dataset, enrich=False)).run()
