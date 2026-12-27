# Unwrapped

Spotify wraps. **Unwrapped** reveals.

Run the Spotify listening dashboard with [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run main.py
```

Open [http://127.0.0.1:8050](http://127.0.0.1:8050). The bubble cloud shows the 10 songs, genres, or artists with the most listening time. Circle area represents listening time, and positions are only used to arrange the circles. Use the selector in the chart header to change the grouping.

The ridgeline below the cloud shows each hour’s percentage of all listening on that weekday, using the clock times in the export. Playback durations are treated as continuous intervals ending at the recorded timestamps and are split across any hour boundaries.

The Premium chart averages listening hours for each calendar month across years. It excludes partial months at the ends of the export and counts complete months with no plays as zero.

The left-column card groups the year slider with the bubble cloud, ridgeline, and Premium chart it filters. Each handle marks January 1 of its year, so a range of 2023 to 2024 shows only 2023. The Appearance toolbar adjusts the chart cards' opacity, resamples the lyric background, and opens the GitHub repository.

When `data/background-lyrics.csv` is present, each page load samples up to 20 distinct entries from its `excerpt` column. The phrases drift across the full dashboard and scroll with it. They stay still relative to the page when reduced motion is enabled.

The Discovery Map uses the full listening history. It identifies songs by track and artist name, then counts each song once in the country of its earliest recorded play. Color shows discoveries per listening hour in that country. Hover for the raw count and listening time. [Map boundaries from Plotly’s UN-based geodata](https://plotly.com/blog/improved-map-accuracy-plotlyjs-un-geodata/).

The concert shortlist ranks your 20 most-listened artists by the percentage of their MusicBrainz catalog you have heard. It uses official albums, EPs, and singles, excluding compilations, live releases, and remixes. Matches use track title and album when needed. Hide fills the slot with the next ranked artist, and Reset restores the first 10. The bundled snapshot covers the default export’s top 20 and works without live API calls. Refresh it with `uv run refresh_musicbrainz.py`. [MusicBrainz catalog data and licensing](https://musicbrainz.org/doc/About/Data_License).

Listening mood uses today’s listening in your browser’s time zone, or the latest listening day in the export. Choose a date to view that day, or clear the picker to return to the automatic date. The card splits each play’s time among its distinct mood hints and shows Mixed when the leading two differ by less than 10 percentage points. The energy dial starts in the middle and adds one step for each elevated play or subtracts one step for each lower-energy play. Unspecified and conflicting tags leave the dial unchanged. A net difference of 80 plays reaches either end of the dial. Both estimates use the genre associations in `catalog/genre_moods.csv`.

The app loads the tab-separated export at `data/dataset_full.csv` by default. To use a different file with the same columns, set `SPOTIDASH_DATASET`:

```sh
SPOTIDASH_DATASET=data/dataset_vis.csv uv run main.py
```
