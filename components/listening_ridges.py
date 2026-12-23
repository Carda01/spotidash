import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
HOURS_PER_DAY = 24
MILLISECONDS_PER_HOUR = 3_600_000
END_OF_DAY = 23 + 59 / 60


def weekly_listening_share(plays: pd.DataFrame) -> pd.DataFrame:
    """Split estimated playback intervals into hours and normalize each weekday."""
    timestamps = pd.to_datetime(plays["ts"], format="mixed", utc=True, errors="coerce")
    valid = timestamps.notna() & plays["ms_played"].gt(0)
    timestamps = timestamps.loc[valid]
    time_of_day_ms = (timestamps - timestamps.dt.normalize()).dt.total_seconds() * 1000
    end_ms = (
        timestamps.dt.dayofweek * HOURS_PER_DAY * MILLISECONDS_PER_HOUR + time_of_day_ms
    ).to_numpy()
    start_ms = end_ms - plays.loc[valid, "ms_played"].to_numpy(dtype=float)

    totals = np.zeros(len(WEEKDAYS) * HOURS_PER_DAY)
    # Spotify records an end time and duration. Treat each play as a continuous interval.
    while start_ms.size:
        hour = np.floor_divide(start_ms, MILLISECONDS_PER_HOUR).astype(int)
        segment_end = np.minimum(end_ms, (hour + 1) * MILLISECONDS_PER_HOUR)
        np.add.at(totals, hour % totals.size, segment_end - start_ms)
        continues = segment_end < end_ms
        start_ms = segment_end[continues]
        end_ms = end_ms[continues]

    weekday_hours = pd.DataFrame(totals.reshape(len(WEEKDAYS), HOURS_PER_DAY), index=WEEKDAYS)
    weekday_totals = weekday_hours.sum(axis=1).replace(0, np.nan)
    return weekday_hours.div(weekday_totals, axis=0).fillna(0) * 100


def listening_ridgeplot(share: pd.DataFrame) -> go.Figure:
    figure = go.Figure()
    figure.update_layout(
        template="plotly_white",
        margin=dict(l=12, r=28, t=15, b=36),
        font=dict(family="Inter, system-ui, sans-serif", color="#3c4842", size=12),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        hoverlabel=dict(bgcolor="#192a22", font_color="#ffffff", align="left"),
        showlegend=False,
        xaxis=dict(
            range=[0, END_OF_DAY],
            tickvals=[0, 6, 12, 18, END_OF_DAY],
            ticktext=["00:00", "06:00", "12:00", "18:00", "23:59"],
            gridcolor="#e8ede8",
            zeroline=False,
            fixedrange=True,
        ),
        yaxis=dict(
            tickvals=list(range(len(WEEKDAYS))),
            ticktext=list(reversed(WEEKDAYS)),
            range=[-0.18, len(WEEKDAYS) + 0.42],
            automargin=True,
            showgrid=False,
            zeroline=False,
            fixedrange=True,
        ),
    )

    peak = share.to_numpy().max()
    if peak == 0:
        figure.add_annotation(
            text="No listening time is available for this view.",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
            bgcolor="#ffffff",
        )
        return figure

    x = [0, *(hour + 0.5 for hour in range(HOURS_PER_DAY)), END_OF_DAY]
    hour_labels = [f"{hour:02}:00–{hour:02}:59" for hour in range(HOURS_PER_DAY)]
    hour_labels = [hour_labels[0], *hour_labels, hour_labels[-1]]
    for baseline, weekday in enumerate(reversed(WEEKDAYS)):
        values = share.loc[weekday].tolist()
        values = [values[0], *values, values[-1]]
        figure.add_trace(
            go.Scatter(
                x=[0, END_OF_DAY],
                y=[baseline, baseline],
                mode="lines",
                line=dict(color="#dce8df", width=1),
                hoverinfo="skip",
            )
        )
        figure.add_trace(
            go.Scatter(
                x=x,
                y=[baseline + value / peak * 1.2 for value in values],
                customdata=list(zip(hour_labels, values)),
                name=weekday,
                mode="lines",
                line=dict(color="#26775e", width=2),
                fill="tonexty",
                fillcolor="rgba(38, 119, 94, 0.24)",
                hovertemplate=(
                    f"<b>{weekday} · %{{customdata[0]}}</b>"
                    "<br>%{customdata[1]:.1f}% of the day’s listening<extra></extra>"
                ),
            )
        )

    return figure


def listening_ridges_card(plays: pd.DataFrame) -> html.Section:
    return html.Section(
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
                    figure=listening_ridgeplot(weekly_listening_share(plays)),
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
    )
