import os
from functools import lru_cache

import pandas as pd
from dash import ClientsideFunction, Dash, Input, Output, State, dcc, html, no_update
from flask import render_template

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
from components.top_listening import (
    VIEWS,
    bubble_bounds,
    bubble_chart,
    bubble_positions,
    top_listening_card,
    top_listening_time,
)
from reader import load_dataset, plays_in_period


APP_TITLE = "Unwrapped"


def appearance_toolbar(about_url: str) -> html.Section:
    return html.Section(
        [
            html.Header(
                [
                    html.H2("Appearance", id="appearance-title"),
                    html.Div(
                        [
                            html.A("About", href=about_url, className="toolbar-action"),
                            html.A(
                                ["GitHub", html.Span("↗", **{"aria-hidden": "true"})],
                                href="https://github.com/Carda01/spotidash",
                                target="_blank",
                                rel="noopener noreferrer",
                                className="toolbar-action",
                            ),
                        ],
                        className="appearance-links",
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
                                    html.Span("Card opacity", id="card-wash-label"),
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

    @lru_cache(maxsize=len(VIEWS))
    def full_ranking(view: str) -> pd.DataFrame:
        return top_listening_time(initial_plays, view)

    @lru_cache(maxsize=len(VIEWS))
    def story_bubble_layouts(view: str):
        all_time = full_ranking(view)
        duration_scale = all_time["ms_played"].max()
        rankings = {
            year: top_listening_time(selected_listening([first_year, year])[0], view)
            for year in range(first_year + 1, end_year)
        }
        rankings[end_year] = all_time
        positions = {
            year: bubble_positions(ranking, view, duration_scale)
            for year, ranking in rankings.items()
        }
        # A fixed scale and viewport make growth across years visible.
        all_positions = [bubble for frame in positions.values() for bubble in frame.values()]
        return rankings, positions, bubble_bounds(all_positions) if all_positions else None

    app = Dash(__name__, title=APP_TITLE)

    @app.server.get(f"{app.config.routes_pathname_prefix}about", strict_slashes=False)
    def about() -> str:
        return render_template(
            "about.html",
            app_title=APP_TITLE,
            dashboard_url=app.get_relative_path("/"),
            logo_url=app.get_asset_url("unwrapped-logo.png"),
            favicon_url=app.get_asset_url("favicon.ico"),
            diagram_url=app.get_asset_url("about-dashboard-layout.png"),
            opacity_toolbar_url=app.get_asset_url("about-opacity-toolbar.png"),
            lyric_stickers_url=app.get_asset_url("about-lyric-stickers.png"),
            top_listening_url=app.get_asset_url("about-top-listening.png"),
            listening_hours_url=app.get_asset_url("about-listening-hours.png"),
            monthly_listening_url=app.get_asset_url("about-monthly-listening.png"),
            year_range_url=app.get_asset_url("about-year-range.png"),
            listening_mood_url=app.get_asset_url("about-listening-mood.png"),
            discovery_map_url=app.get_asset_url("about-discovery-map.png"),
            concert_shortlist_url=app.get_asset_url("about-concert-shortlist.png"),
            stylesheet_url=app.get_asset_url("dashboard.css"),
        )

    # Keep tick labels legible for imports spanning many years. The handles still move in one-year steps.
    year_span = end_year - first_year
    mark_step = max(1, (year_span + 7) // 8)
    marked_years = [*range(first_year, end_year - mark_step // 2, mark_step), end_year]
    year_range = html.Section(
        [
            dcc.Interval(id="year-playback-clock", interval=1600, disabled=True),
            dcc.Store(id="year-playback-paused", data=False),
            dcc.Store(id="year-story-frame"),
            dcc.Store(id="rendered-years", data=initial_years),
            html.Header(
                [
                    html.H2("Year range", id="year-range-title"),
                    html.Div(
                        [
                            html.P(initial_label, id="year-range-summary", **{"aria-live": "polite"}),
                            html.Button(
                                "Play",
                                id="year-playback-button",
                                className="toolbar-action year-playback-button",
                                n_clicks=0,
                                disabled=year_span == 1,
                                **{"aria-controls": "year-range"},
                            ),
                        ],
                        className="year-range-actions",
                    ),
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
            top_listening_card(app, full_ranking("song")),
            listening_ridges_card(initial_plays),
            monthly_listening_card(initial_plays, initial_coverage),
        ],
        id="left-column",
        className="listening-panel",
        **{"aria-label": "Listening charts by year"},
    )

    right_column = html.Div(
        [
            appearance_toolbar(app.get_relative_path("/about")),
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
                    html.Img(
                        src=app.get_asset_url("unwrapped-logo.png"),
                        alt="",
                        className="app-mark",
                    ),
                    html.H1(APP_TITLE),
                    html.P(["Spotify wraps. ", html.Strong(APP_TITLE), " reveals."], className="app-subtitle"),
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

    app.clientside_callback(
        ClientsideFunction(namespace="year_playback", function_name="advance"),
        Output("year-range", "value"),
        Output("year-playback-clock", "disabled"),
        Output("year-playback-button", "children"),
        Output("year-playback-paused", "data"),
        Output("year-story-frame", "data"),
        Input("year-playback-button", "n_clicks"),
        Input("year-playback-clock", "n_intervals"),
        Input("year-range", "value"),
        State("year-range", "min"),
        State("year-range", "max"),
        State("year-playback-clock", "disabled"),
        State("year-playback-paused", "data"),
        State("rendered-years", "data"),
        prevent_initial_call=True,
    )

    @app.callback(
        Output("top-listening-chart", "figure"),
        Output("top-listening-chart", "hoverData"),
        Output("ranking-title", "children"),
        Output("genre-note", "children"),
        Output("listening-hours", "figure"),
        Output("monthly-listening", "figure"),
        Output("year-range-summary", "children"),
        Output("rendered-years", "data"),
        Input("year-range", "value"),
        Input("ranking-view", "value"),
        Input("year-story-frame", "data"),
        State("rendered-years", "data"),
        prevent_initial_call=True,
    )
    def update_listening(years: list[int], view: str, story_frame: int | None, rendered_years: list[int]):
        selected, coverage = selected_listening(years) if has_timestamps else (plays, initial_coverage)
        genre_note = "A play can count toward more than one genre." if view == "genre" and "genres" in selected else ""
        if has_timestamps and years == [first_year, story_frame]:
            rankings, positions, bounds = story_bubble_layouts(view)
            bubbles = bubble_chart(
                rankings[story_frame],
                view,
                positions=positions[story_frame],
                bounds=bounds,
                color_max=rankings[end_year]["ms_played"].max(),
            )
        else:
            story_frame = None
            bubbles = bubble_chart(top_listening_time(selected, view), view)

        bubbles.update_layout(meta={"story_frame": story_frame})
        ranking = (
            bubbles,
            None,
            f"My Top 10 {VIEWS[view]}",
            genre_note,
        )
        if years == rendered_years:
            return (*ranking, no_update, no_update, no_update, no_update)

        return (
            *ranking,
            listening_ridgeplot(weekly_listening_share(selected)).update_layout(meta={"story_frame": story_frame}),
            monthly_listening_chart(average_monthly_listening(selected, coverage)).update_layout(meta={"story_frame": story_frame}),
            year_selection_text(*years),
            years,
        )

    return app


if __name__ == "__main__":
    dataset = os.environ.get("SPOTIDASH_DATASET", "dataset_full.csv")
    create_app(load_dataset(dataset, enrich=False)).run()
