from calendar import month_abbr, month_name

import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html


def average_monthly_listening(
    data: pd.DataFrame, coverage: tuple[pd.Timestamp, pd.Timestamp] | None = None
) -> pd.DataFrame:
    """Average calendar-month listening hours across full months in the export."""
    timestamps = pd.to_datetime(data["ts"], format="mixed", utc=True, errors="coerce")
    timestamps = timestamps.dt.tz_localize(None)
    first, last = coverage if coverage is not None else (timestamps.min(), timestamps.max())
    months = pd.Index(range(1, 13))
    if pd.isna(first):
        return pd.DataFrame({"hours": float("nan"), "years": 0}, index=months)

    first_month = first.to_period("M") + int(first.day != 1)
    last_month = last.to_period("M") - int(last.day != last.days_in_month)
    complete_months = pd.period_range(first_month, last_month, freq="M")
    totals = pd.Series(0.0, index=complete_months)

    valid = timestamps.notna() & data["ms_played"].gt(0)
    ends = timestamps.loc[valid]
    starts = ends - pd.to_timedelta(data.loc[valid, "ms_played"], unit="ms")
    # Allocate each part of a play to the calendar month it falls in.
    while not starts.empty:
        month = starts.dt.to_period("M")
        next_month = (month + 1).dt.to_timestamp()
        segment_ends = ends.where(ends < next_month, next_month)
        hours = (segment_ends - starts).dt.total_seconds() / 3600
        totals += hours.groupby(month).sum().reindex(complete_months, fill_value=0)
        continues = segment_ends < ends
        starts = segment_ends.loc[continues]
        ends = ends.loc[continues]

    by_month = totals.groupby(complete_months.month)
    return pd.DataFrame({
        "hours": by_month.mean().reindex(months),
        "years": by_month.size().reindex(months, fill_value=0),
    })


def monthly_listening_chart(averages: pd.DataFrame) -> go.Figure:
    labels = [month_abbr[month] for month in averages.index]
    figure = go.Figure(
        go.Bar(
            x=labels,
            y=averages["hours"].tolist(),
            customdata=[
                [month_name[month], years] for month, years in averages["years"].items()
            ],
            marker_color="#26775e",
            marker_cornerradius=4,
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>%{y:,.1f} hours on average"
                "<br>Years included: %{customdata[1]}<extra></extra>"
            ),
        )
    )
    figure.update_layout(
        template="plotly_white",
        margin=dict(l=12, r=18, t=16, b=36),
        font=dict(family="Inter, system-ui, sans-serif", color="#3c4842", size=12),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        hoverlabel=dict(bgcolor="#192a22", font_color="#ffffff", align="left"),
        bargap=0.28,
        xaxis=dict(
            type="category",
            categoryorder="array",
            categoryarray=labels,
            fixedrange=True,
        ),
        yaxis=dict(
            title=dict(text="Average listening time (hours)", standoff=10),
            automargin=True,
            rangemode="tozero",
            gridcolor="#e8ede8",
            zerolinecolor="#dce8df",
            fixedrange=True,
        ),
    )
    if not averages["years"].any():
        figure.add_annotation(
            text="No complete months in this export.",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
            bgcolor="#ffffff",
        )
    return figure


def monthly_listening_card(
    plays: pd.DataFrame, coverage: tuple[pd.Timestamp, pd.Timestamp]
) -> html.Section:
    return html.Section(
        [
            html.Header(
                html.H2("When should I pay for premium", id="monthly-listening-title"),
                className="chart-heading",
            ),
            html.Div(
                dcc.Graph(
                    id="monthly-listening",
                    figure=monthly_listening_chart(average_monthly_listening(plays, coverage)),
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
    )
