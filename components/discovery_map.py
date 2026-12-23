import pandas as pd
import plotly.graph_objects as go
import pycountry
from dash import Dash, dcc, html

from reader import country_to_alpha2


def country_discoveries(plays: pd.DataFrame) -> pd.DataFrame:
    """Attribute a song's first recorded listen to its country and count it once."""
    countries = {}
    for location in plays["conn_country"].dropna().unique():
        if not isinstance(location, str):
            continue
        code = location.strip()
        country = pycountry.countries.get(alpha_2=code) or pycountry.countries.get(alpha_3=code)
        if country is None:
            alpha_2 = country_to_alpha2(location)
            if alpha_2 is not None:
                country = pycountry.countries.get(alpha_2=alpha_2)
        if country is not None:
            countries[location] = country.alpha_3

    located = plays.assign(country=plays["conn_country"].map(countries))
    hours = located.groupby("country")["ms_played"].sum() / 3_600_000
    track = located["track_name"].astype("string").str.strip().replace("", pd.NA)
    artist = located["artist_name"].astype("string").str.strip().replace("", pd.NA)
    started_at = located["ts"] - pd.to_timedelta(located["ms_played"], unit="ms")
    discoveries = (
        located.assign(track=track, artist=artist, started_at=started_at)
        .dropna(subset=["track", "artist", "started_at"])
        .sort_values("started_at", kind="stable")
        .drop_duplicates(["track", "artist"])
        .groupby("country")
        .size()
        .reindex(hours.index, fill_value=0)
    )
    return pd.DataFrame({
        "name": [pycountry.countries.get(alpha_3=code).name for code in hours.index],
        "discoveries": discoveries,
        "hours": hours,
        "rate": discoveries / hours,
    })


def discovery_choropleth(summary: pd.DataFrame) -> go.Figure:
    figure = go.Figure()
    figure.update_layout(
        template="plotly_white",
        margin=dict(l=4, r=4, t=30, b=14),
        font=dict(family="Inter, system-ui, sans-serif", color="#3c4842", size=12),
        paper_bgcolor="#ffffff",
        hoverlabel=dict(bgcolor="#192a22", font_color="#ffffff", align="left"),
    )
    if summary.empty:
        figure.update_xaxes(visible=False)
        figure.update_yaxes(visible=False)
        figure.add_annotation(
            text="No listening locations are available.",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
        )
        return figure

    figure.add_trace(
        go.Choropleth(
            locationmode="ISO-3",
            locations=summary.index.tolist(),
            z=summary["rate"].tolist(),
            zmin=0,
            zmax=summary["rate"].max() or 1,
            colorscale=[
                [0.0, "#dceee2"],
                [0.16, "#a9d0ba"],
                [0.32, "#72af93"],
                [0.6, "#367f63"],
                [1.0, "#084c36"],
            ],
            marker_line_color="#ffffff",
            marker_line_width=0.65,
            text=summary["name"].tolist(),
            customdata=summary[["discoveries", "hours"]].values.tolist(),
            colorbar=dict(
                title=dict(text="Discoveries per hour", side="top"),
                orientation="h",
                y=0,
                yanchor="bottom",
                len=0.72,
                thickness=9,
                outlinewidth=0,
                tickformat="~g",
            ),
            hovertemplate=(
                "<b>%{text}</b><br>%{z:,.2f} discoveries per hour"
                "<br>%{customdata[0]:,.0f} new songs"
                "<br>%{customdata[1]:,.2f} hours listened<extra></extra>"
            ),
        )
    )
    figure.update_geos(
        domain=dict(y=[0.22, 1]),
        projection_type="natural earth",
        fitbounds="locations",
        resolution=50,
        showframe=False,
        showland=True,
        landcolor="#edf0ec",
        showocean=True,
        oceancolor="#f8faf8",
        showcountries=True,
        countrycolor="#d5ddd6",
        coastlinecolor="#d5ddd6",
        bgcolor="#ffffff",
    )
    return figure


def discovery_map_card(app: Dash, plays: pd.DataFrame) -> html.Section:
    return html.Section(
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
