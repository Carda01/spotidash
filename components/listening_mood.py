import json
from collections import Counter
from datetime import date, timedelta
from itertools import accumulate
from math import cos, pi, radians, sin
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, State, dcc, html

from components.chart_theme import CHART_ACCENT, CHART_GRID, CHART_INK, CHART_TEMPLATE
from reader import plays_in_period

MOOD_CATALOG = Path(__file__).resolve().parents[1] / "catalog" / "genre_moods.csv"
ENERGY_HINTS = {"Lower", "Elevated"}
ENERGY_LABELS = ("Mellow", "Easygoing", "Balanced", "Lively", "High-energy")
ENERGY_FULL_SCALE = 80
ENERGY_HALF_SWEEP = 130
MOOD_TIE_MARGIN = 0.1


def local_day_start(day: date, zone: ZoneInfo) -> pd.Timestamp:
    return (
        pd.Timestamp(day)
        .tz_localize(zone, ambiguous=True, nonexistent="shift_forward")
        .tz_convert("UTC")
        .tz_localize(None)
    )


def daily_plays(
    plays: pd.DataFrame, today: date, zone: ZoneInfo
) -> tuple[date | None, pd.DataFrame]:
    start = local_day_start(today, zone)
    end = local_day_start(today + timedelta(days=1), zone)
    selected = plays_in_period(plays, start, end)
    if not selected.empty:
        return today, selected

    last_end = plays.loc[plays["ts"].le(start), "ts"].max()
    if pd.isna(last_end):
        return None, selected

    # A playback ending at midnight contributed its last instant to the prior day.
    last_day = (
        (last_end - pd.Timedelta(nanoseconds=1)).tz_localize("UTC").tz_convert(zone).date()
    )
    return last_day, plays_in_period(
        plays, local_day_start(last_day, zone), local_day_start(last_day + timedelta(days=1), zone)
    )


def summarize_mood(
    plays: pd.DataFrame, lookup: dict[str, tuple[str, str]]
) -> tuple[str, float, list[int]]:
    genre_column = "genres" if "genres" in plays.columns else "genre"
    mood_time = Counter()
    energy_steps = []
    ordered = plays.sort_values("ts", kind="stable")
    for genre_text, duration in ordered[[genre_column, "ms_played"]].itertuples(index=False):
        if not isinstance(genre_text, str):
            continue
        tags = {tag.strip().casefold() for tag in genre_text.split(",")}
        hints = [lookup[tag] for tag in tags if tag in lookup]
        moods = {mood for mood, _ in hints if mood != "Varied / unclear"}
        energies = {energy for _, energy in hints} & ENERGY_HINTS
        for mood in moods:
            mood_time[mood] += duration / len(moods)
        if energies == {"Elevated"}:
            energy_steps.append(1)
        elif energies == {"Lower"}:
            energy_steps.append(-1)

    total = plays["ms_played"].sum()
    mood_total = mood_time.total()
    mood = "Mood unclear"
    leading = mood_time.most_common(2)
    if leading:
        mood = leading[0][0]
        if len(leading) == 2 and leading[0][1] - leading[1][1] < MOOD_TIE_MARGIN * mood_total:
            mood = "Mixed"

    return mood, 100 * mood_total / total if total else 0, energy_steps


def energy_gauge(has_plays: bool) -> go.Figure:
    center = pi / 2
    half_sweep = radians(ENERGY_HALF_SWEEP)
    needle_opacity = 1 if has_plays else 0

    def arc(start: float, stop: float, color: str) -> go.Scatter:
        angles = [start + (stop - start) * step / 100 for step in range(101)]
        return go.Scatter(
            x=[cos(angle) for angle in angles],
            y=[sin(angle) for angle in angles],
            mode="lines",
            line=dict(color=color, width=13, simplify=False),
            hoverinfo="skip",
        )

    figure = go.Figure([
        arc(center + half_sweep, center - half_sweep, CHART_GRID),
        arc(center, center + half_sweep, CHART_ACCENT),
        arc(center, center - half_sweep, CHART_ACCENT),
        go.Scatter(
            x=[0],
            y=[0],
            mode="markers",
            marker=dict(color=CHART_INK, size=9),
            opacity=needle_opacity,
            hoverinfo="skip",
        ),
        # The last trace points right at rest. CSS rotates it around the left end.
        go.Scatter(
            x=[0, 0.84],
            y=[0, 0],
            mode="lines",
            line=dict(color=CHART_INK, width=3),
            opacity=needle_opacity,
            hoverinfo="skip",
        ),
    ])
    for position, label in zip((-1, -0.5, 0, 0.5, 1), ENERGY_LABELS):
        angle = center - position * half_sweep
        side_label = abs(position) == 0.5
        radius = 1.18 if side_label else 1.19
        figure.add_annotation(
            x=radius * cos(angle),
            y=radius * sin(angle),
            text=label,
            showarrow=False,
            xanchor=("right" if position < 0 else "left") if side_label else "center",
            yanchor="bottom" if side_label else "middle",
            yshift=-7 if side_label else 0,
        )
    figure.update_layout(
        template=CHART_TEMPLATE,
        margin=dict(l=8, r=8, t=8, b=4),
        showlegend=False,
        xaxis=dict(visible=False, fixedrange=True, range=[-1.88, 1.88], constrain="domain"),
        yaxis=dict(
            visible=False, fixedrange=True, range=[-0.93, 1.33], constrain="domain", scaleanchor="x"
        ),
    )
    return figure


def energy_display(day: date, steps: list[int], play_count: int) -> html.Div:
    positions = [
        max(-1, min(1, count / ENERGY_FULL_SCALE))
        for count in accumulate(steps, initial=0)
    ]
    elevated = steps.count(1)
    lower = steps.count(-1)
    unspecified = play_count - len(steps)
    counts = f"{elevated} elevated · {lower} lower · {unspecified} unspecified"
    if steps:
        initial_label = "Balanced"
        final_label = ENERGY_LABELS[int((positions[-1] + 1) * 2 + 0.5)]
    else:
        initial_label = "No clear energy tags" if play_count else "No energy reading"
        final_label = initial_label

    return html.Div(
        [
            html.H3("Listening energy"),
            html.Div(
                [
                    html.Div(
                        dcc.Graph(
                            id="daily-energy-gauge",
                            figure=energy_gauge(has_plays=play_count > 0),
                            config={"displayModeBar": False},
                            responsive=True,
                        ),
                        className="daily-energy-dial",
                    ),
                    html.Div(initial_label, className="daily-energy-reading", **{"aria-hidden": "true"}),
                ],
                key=f"energy-{day.isoformat()}",
                className="daily-energy-gauge",
                style={"--energy-half-sweep": f"{ENERGY_HALF_SWEEP}deg"},
                role="img",
                **{
                    "aria-label": f"{final_label}. {counts}.",
                    "data-energy-positions": json.dumps(positions),
                    "data-energy-labels": "|".join(ENERGY_LABELS),
                },
            ),
            html.P(counts, className="daily-mood-note daily-energy-counts"),
        ],
        className="daily-energy",
    )


def listening_mood_card(app: Dash, plays: pd.DataFrame) -> html.Section:
    catalog = pd.read_csv(MOOD_CATALOG, keep_default_na=False)
    lookup = {
        genre.casefold(): (mood, energy)
        for genre, mood, energy in catalog[["genre", "mood_hint", "energy_hint"]].itertuples(index=False)
    }

    def card_content(zone: ZoneInfo, today: date, chosen_day: date | None = None) -> tuple[str, list, date]:
        if chosen_day is None:
            day, selected = daily_plays(plays, today, zone)
        else:
            day = chosen_day
            selected = plays_in_period(
                plays, local_day_start(day, zone), local_day_start(day + timedelta(days=1), zone)
            )
        if day is None:
            return (
                "No dated plays",
                [
                    html.P("Load a listening export with dated plays to see an estimate.", className="daily-mood-note"),
                    energy_display(today, [], 0),
                ],
                today,
            )

        day_label = f"{day:%b} {day.day}, {day.year}"
        if day == today:
            day_label = f"Today · {day_label}"
        elif chosen_day is None:
            day_label = f"Last listening day · {day_label}"
        if selected.empty:
            return day_label, [
                html.P("No plays on this day.", className="daily-mood-note"),
                energy_display(day, [], 0),
            ], day

        mood, mood_coverage, steps = summarize_mood(selected, lookup)
        body = [
            html.Div(
                [
                    html.P(mood, className="daily-mood-value"),
                    html.P(f"Mood hints cover {mood_coverage:.0f}% of listening time.", className="daily-mood-note"),
                ],
                className="daily-mood-result",
            ),
            energy_display(day, steps, len(selected)),
        ]
        return day_label, body, day

    app.clientside_callback(
        """
        function (_, previous) {
            const now = new Date();
            const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
            const day = [now.getFullYear(), now.getMonth() + 1, now.getDate()].join("-");
            if (previous && previous.zone === zone && previous.day === day) {
                return window.dash_clientside.no_update;
            }
            return {zone, day};
        }
        """,
        Output("daily-mood-clock", "data"),
        Input("daily-mood-minute", "n_intervals"),
        State("daily-mood-clock", "data"),
    )

    @app.callback(
        Output("daily-mood-date", "children"),
        Output("daily-mood-body", "children"),
        Output("daily-mood-picker", "max_date_allowed"),
        Output("daily-mood-picker", "initial_visible_month"),
        Input("daily-mood-clock", "data"),
        Input("daily-mood-picker", "date"),
        prevent_initial_call=True,
    )
    def update_mood(clock: dict | None, selected_date: str | None) -> tuple[str, list, date, date]:
        try:
            zone = ZoneInfo(clock["zone"])
        except (KeyError, TypeError, ValueError, ZoneInfoNotFoundError):
            zone = ZoneInfo("UTC")
        chosen_day = date.fromisoformat(selected_date) if selected_date else None
        today = pd.Timestamp.now(tz=zone).date()
        label, body, displayed_day = card_content(zone, today, chosen_day)
        return label, body, today, displayed_day.replace(day=1)

    utc = ZoneInfo("UTC")
    today = pd.Timestamp.now(tz=utc).date()
    label, body, initial_day = card_content(utc, today)
    first_end = plays["ts"].min()
    return html.Section(
        [
            dcc.Store(id="daily-mood-clock"),
            dcc.Interval(id="daily-mood-minute", interval=60_000),
            html.Header(
                [
                    html.Div([
                        html.H2("Listening mood", id="daily-mood-title"),
                        html.P(label, id="daily-mood-date", **{"aria-live": "polite"}),
                    ]),
                    dcc.DatePickerSingle(
                        id="daily-mood-picker",
                        className="daily-mood-picker",
                        placeholder="Choose a day",
                        display_format="MMM D, YYYY",
                        min_date_allowed=first_end.date() - timedelta(days=1) if pd.notna(first_end) else None,
                        max_date_allowed=today,
                        initial_visible_month=initial_day.replace(day=1),
                        first_day_of_week=1,
                        clearable=True,
                        disabled=plays.empty,
                    ),
                ],
                className="chart-heading daily-mood-heading",
            ),
            html.Div(body, id="daily-mood-body", className="daily-mood-body", **{"aria-live": "polite"}),
        ],
        className="chart-card daily-mood-card",
        **{"aria-labelledby": "daily-mood-title"},
    )
