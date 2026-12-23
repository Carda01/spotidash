import os

import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, dcc, html

from components.concert_shortlist import concert_shortlist
from components.discovery_map import discovery_map_card
from components.listening_mood import listening_mood_card
from components.listening_ridges import (
    listening_ridgeplot,
    listening_ridges_card,
    weekly_listening_share,
)
from components.lyric_background import lyric_background
from components.monthly_listening import (
    average_monthly_listening,
    monthly_listening_card,
    monthly_listening_chart,
)
from components.top_listening import top_listening_card
from reader import load_dataset, plays_in_period


def appearance_toolbar() -> html.Section:
    return html.Section(
        [
            html.Header(
                [
                    html.H2("Appearance", id="appearance-title"),
                    html.A(
                        ["GitHub", html.Span("↗", **{"aria-hidden": "true"})],
                        href="https://github.com/Carda01/spotidash",
                        target="_blank",
                        rel="noopener noreferrer",
                        className="toolbar-action",
                    ),
                ],
                className="dashboard-toolbar-heading",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Span("Card wash", id="card-wash-label"),
                                    html.Output("86%", id="card-wash-value"),
                                ],
                                className="card-wash-heading",
                            ),
                            dcc.Slider(
                                id="card-wash",
                                min=65,
                                max=100,
                                step=1,
                                value=86,
                                marks=None,
                                allow_direct_input=False,
                                updatemode="drag",
                                persistence=True,
                                persistence_type="local",
                            ),
                        ],
                        className="card-wash-control",
                        role="group",
                        **{"aria-labelledby": "card-wash-label"},
                    ),
                    html.Button(
                        [html.Span("↻", **{"aria-hidden": "true"}), "Refresh background"],
                        id="refresh-background",
                        n_clicks=0,
                        className="toolbar-action",
                    ),
                ],
                className="appearance-controls",
            ),
        ],
        className="dashboard-toolbar appearance-toolbar liquid-glass",
        **{"aria-labelledby": "appearance-title"},
    )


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
        return plays_in_period(plays, start, end), coverage

    initial_years = [first_year, end_year]
    initial_label = "No dated listening history."
    initial_plays, initial_coverage = plays, (first, last)
    if has_timestamps:
        initial_plays, initial_coverage = selected_listening(initial_years)
        initial_label = year_selection_text(*initial_years)

    app = Dash(__name__, title="Spotidash")
    # Keep tick labels legible for imports spanning many years. The handles still move in one-year steps.
    year_span = end_year - first_year
    mark_step = max(1, (year_span + 7) // 8)
    marked_years = [*range(first_year, end_year - mark_step // 2, mark_step), end_year]
    year_range = html.Section(
        [
            html.Header(
                [
                    html.H2("Year range", id="year-range-title"),
                    html.P(initial_label, id="year-range-summary", **{"aria-live": "polite"}),
                ],
                className="dashboard-toolbar-heading year-range-heading",
            ),
            html.Div(
                [
                    dcc.RangeSlider(
                        id="year-range",
                        min=first_year,
                        max=end_year,
                        value=initial_years,
                        step=1,
                        marks={year: str(year) for year in marked_years} if has_timestamps else {},
                        allowCross=False,
                        pushable=1,
                        disabled=year_span == 1,
                        allow_direct_input=False,
                        tooltip={"placement": "top"},
                    ),
                    html.P(
                        "Filters the three charts in this card. Each handle marks January 1.",
                        id="year-range-note",
                    ),
                ],
                className="year-range-slider",
            ),
        ],
        className="dashboard-toolbar year-range-toolbar liquid-glass",
        **{"aria-labelledby": "year-range-title", "aria-describedby": "year-range-note"},
    )
    left_column = html.Section(
        [
            year_range,
            top_listening_card(
                app,
                initial_plays,
                lambda years: selected_listening(years)[0] if has_timestamps else plays,
            ),
            listening_ridges_card(initial_plays),
            monthly_listening_card(initial_plays, initial_coverage),
        ],
        id="left-column",
        className="listening-panel",
        **{"aria-label": "Listening charts by year"},
    )

    right_column = html.Div(
        [
            appearance_toolbar(),
            listening_mood_card(app, plays),
            discovery_map_card(app, plays),
            concert_shortlist(app, plays),
        ],
        id="right-column",
    )
    dashboard = html.Main(
        [
            html.Header(
                [
                    html.Span(
                        [html.I(), html.I(), html.I()],
                        className="app-mark",
                        **{"aria-hidden": "true"},
                    ),
                    html.H1("Spotidash"),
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

    def layout() -> html.Div:
        return html.Div(
            [html.Div(lyric_background(), id="background-layer"), dashboard],
            id="dashboard-scene",
            className="dashboard-scene",
        )

    app.layout = layout

    app.clientside_callback(
        """
        function (wash) {
            const percent = `${wash}%`;
            return [{"--card-wash-opacity": percent}, percent];
        }
        """,
        Output("dashboard-scene", "style"),
        Output("card-wash-value", "children"),
        Input("card-wash", "value"),
    )
    app.callback(
        Output("background-layer", "children"),
        Input("refresh-background", "n_clicks"),
        prevent_initial_call=True,
    )(lyric_background)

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
