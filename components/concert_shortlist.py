import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

import pandas as pd
from dash import ALL, Dash, Input, Output, State, ctx, dcc, html
from dash.exceptions import PreventUpdate

CATALOG_PATH = Path(__file__).resolve().parents[1] / "catalog" / "musicbrainz-artists.json"
ARTIST_LIMIT = 20
VISIBLE_ARTISTS = 10


def music_title_key(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = re.sub(r"\s*[\[(]\s*(?:feat\.?|ft\.?|with)\s+[^)\]]*[)\]]", "", value)
    return "".join(character for character in value if character.isalnum())


def top_concert_artists(plays: pd.DataFrame) -> list[str]:
    return (
        plays.assign(artist=plays["artist_name"].astype("string").str.strip().replace("", pd.NA))
        .groupby("artist")["ms_played"]
        .sum()
        .nlargest(ARTIST_LIMIT)
        .index.tolist()
    )


def concert_coverage(plays: pd.DataFrame, catalog: dict) -> list[dict]:
    rankings = []
    artist_names = plays["artist_name"].astype("string").str.strip()
    for artist in top_concert_artists(plays):
        release_catalog = catalog.get(artist)
        if not release_catalog or not release_catalog["recordings"]:
            continue

        recordings = release_catalog["recordings"]
        title_index = defaultdict(set)
        album_keys = {}
        for recording_id, recording in recordings.items():
            album_keys[recording_id] = {music_title_key(album) for album in recording["albums"]}
            for title in recording["titles"]:
                title_index[music_title_key(title)].add(recording_id)

        heard = set()
        listens = plays.loc[artist_names.eq(artist), ["track_name", "album_name"]]
        for title, album in listens.dropna(subset=["track_name"]).drop_duplicates().itertuples(index=False):
            matches = title_index[music_title_key(title)]
            if len(matches) > 1 and isinstance(album, str):
                album_key = music_title_key(album)
                matches = {recording for recording in matches if album_key in album_keys[recording]}
            if len(matches) == 1:
                heard.update(matches)

        rankings.append({
            "id": release_catalog["artist_id"],
            "artist": artist,
            "heard": len(heard),
            "total": len(recordings),
            "percentage": len(heard) / len(recordings) * 100,
        })

    return sorted(rankings, key=lambda row: (-row["percentage"], -row["heard"], row["artist"].casefold()))


def concert_rows(rankings: list[dict], hidden: list[str] | None = None) -> list:
    hidden_ids = set(hidden or [])
    visible = [row for row in rankings if row["id"] not in hidden_ids][:VISIBLE_ARTISTS]
    if not visible:
        message = "All artists are hidden. Reset to restore them." if rankings else (
            "MusicBrainz catalog data is unavailable for these artists."
        )
        return [html.Li(message, className="concert-empty")]

    rows = []
    for row in visible:
        artist = row["artist"]
        percentage = row["percentage"]
        rows.append(
            html.Li(
                [
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Span(artist, className="concert-artist"),
                                    html.Span(
                                        f"{percentage:.1f}% · {row['heard']} of {row['total']}",
                                        className="concert-count",
                                    ),
                                ],
                                className="concert-row-label",
                            ),
                            html.Div(
                                html.Div(style={"width": f"{percentage:.4f}%"}),
                                className="concert-bar",
                                **{"aria-hidden": "true"},
                            ),
                        ],
                        className="concert-row-data",
                    ),
                    html.Button(
                        "Hide",
                        id={"type": "hide-concert-artist", "artist": row["id"]},
                        n_clicks=0,
                        className="concert-button concert-hide",
                        **{"aria-label": f"Hide {artist}"},
                    ),
                ],
                className="concert-row",
            )
        )
    return rows


def concert_shortlist(app: Dash, plays: pd.DataFrame) -> html.Section:
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8")) if CATALOG_PATH.is_file() else {}
    rankings = concert_coverage(plays, catalog)

    @app.callback(
        Output("concert-hidden-artists", "data"),
        Input({"type": "hide-concert-artist", "artist": ALL}, "n_clicks"),
        Input("concert-reset", "n_clicks"),
        State("concert-hidden-artists", "data"),
        prevent_initial_call=True,
    )
    def update_hidden(_: list[int], __: int, hidden: list[str] | None) -> list[str]:
        button = ctx.triggered_id
        if button == "concert-reset":
            return []
        if isinstance(button, dict):
            clicked = {item["id"]["artist"] for item in ctx.inputs_list[0] if item["value"]}
            if button["artist"] in clicked:
                return sorted(set(hidden or []) | clicked)
        raise PreventUpdate

    @app.callback(
        Output("concert-rows", "children"),
        Input("concert-hidden-artists", "data"),
    )
    def update_rows(hidden: list[str] | None) -> list:
        return concert_rows(rankings, hidden)

    return html.Section(
        [
            dcc.Store(id="concert-hidden-artists", data=[], storage_type="local"),
            html.Header(
                [
                    html.Div(
                        [
                            html.H2("Who should I see live next?", id="concert-title"),
                            html.P("Share of catalog tracks heard at least once"),
                        ],
                    ),
                    html.Button(
                        "Reset",
                        id="concert-reset",
                        n_clicks=0,
                        disabled=not rankings,
                        className="concert-button",
                    ),
                ],
                className="chart-heading concert-heading",
            ),
            html.Ol(concert_rows(rankings), id="concert-rows", className="concert-rows"),
            html.P(
                "Top 20 by listening time · Full history · MusicBrainz catalog",
                className="chart-note",
            ),
        ],
        className="chart-card",
        **{"aria-labelledby": "concert-title"},
    )
