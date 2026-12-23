import os

import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, dcc, html

from concert_shortlist import concert_shortlist
from discovery_map import country_discoveries, discovery_choropleth
from listening_mood import listening_mood_card
from listening_ridges import listening_ridgeplot, weekly_listening_share
from monthly_listening import average_monthly_listening, monthly_listening_chart
from reader import load_dataset, plays_in_period
from top_listening import top_listening_card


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

    app = Dash(__name__, title="Spotidash · Listening history")
    left_column = html.Div(
        [
            top_listening_card(
                app,
                initial_plays,
                lambda years: selected_listening(years)[0] if has_timestamps else plays,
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
        [listening_mood_card(app, plays), discovery_card, concert_shortlist(app, plays)],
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
