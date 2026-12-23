"""
reader.py - Spotify Streaming History Dataset Reader.

Provides flexible loading, type parsing, and enrichment utilities for the
Spotify listening datasets located in the `data/` directory.
"""

from functools import lru_cache
from pathlib import Path
from typing import Optional, Union

import pandas as pd
import pycountry

DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"


def plays_in_period(plays: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Keep the part of each playback interval within the requested time range."""
    ends = plays["ts"]
    starts = ends - pd.to_timedelta(plays["ms_played"], unit="ms")
    overlaps = ends.gt(start) & starts.lt(end)
    ends = ends.loc[overlaps].clip(upper=end)
    starts = starts.loc[overlaps].clip(lower=start)
    return plays.loc[overlaps].assign(ts=ends, ms_played=(ends - starts).dt.total_seconds() * 1000)


@lru_cache(maxsize=128)
def country_to_alpha2(country_name: str) -> Optional[str]:
    """Map a country name to its ISO 3166-1 alpha-2 code using pycountry."""
    if not isinstance(country_name, str) or not country_name.strip():
        return None
    cleaned = country_name.strip()
    try:
        match = pycountry.countries.get(name=cleaned)
        if match:
            return match.alpha_2
        fuzzy = pycountry.countries.search_fuzzy(cleaned)
        return fuzzy[0].alpha_2 if fuzzy else None
    except Exception:
        return None


class SpotifyDatasetReader:
    """Reader for Spotify listening history datasets."""

    def __init__(self, data_dir: Optional[Union[str, Path]] = None):
        self.data_dir = Path(data_dir) if data_dir else DEFAULT_DATA_DIR

    def resolve_path(self, filename_or_path: Union[str, Path]) -> Path:
        """Resolve a filename against self.data_dir or return as absolute path."""
        p = Path(filename_or_path)
        if p.is_file():
            return p
        candidate = self.data_dir / filename_or_path
        if candidate.is_file():
            return candidate
        if not candidate.suffix:
            candidate_csv = candidate.with_suffix(".csv")
            if candidate_csv.is_file():
                return candidate_csv
        raise FileNotFoundError(
            f"Dataset file '{filename_or_path}' not found in '{self.data_dir}' or as direct path."
        )

    def read(
        self,
        filename_or_path: Union[str, Path],
        sep: str = "\t",
        enrich: bool = True,
        nrows: Optional[int] = None,
    ) -> pd.DataFrame:
        """
        Read a Spotify dataset TSV/CSV file into a DataFrame.

        Parameters
        ----------
        filename_or_path : str or Path
            Name of the file in data/ or direct path.
        sep : str, default '\t'
            Delimiter character (all datasets in data/ use tab separation).
        enrich : bool, default True
            Whether to add parsed datetime, time dimensions, duration in minutes,
            and ISO country codes.
        nrows : int, optional
            Number of rows to read (useful for quick previews).
        """
        path = self.resolve_path(filename_or_path)
        df = pd.read_csv(path, sep=sep, nrows=nrows)

        if enrich:
            df = self.enrich(df)
        return df

    def enrich(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add derived temporal, duration, and country dimensions to the dataset."""
        df = df.copy()

        # Parse timestamp
        if "ts" in df.columns:
            df["ts"] = pd.to_datetime(df["ts"])
            df["date"] = df["ts"].dt.date
            df["year"] = df["ts"].dt.year
            df["month"] = df["ts"].dt.month
            df["day_name"] = df["ts"].dt.day_name()
            df["hour"] = df["ts"].dt.hour
            df["year_month"] = df["ts"].dt.to_period("M")

        # Duration in seconds and minutes
        if "ms_played" in df.columns:
            df["sec_played"] = df["ms_played"] / 1000.0
            df["min_played"] = df["ms_played"] / 60000.0

        # Country code enrichment
        if "conn_country" in df.columns:
            unique_countries = df["conn_country"].dropna().unique()
            country_map = {c: country_to_alpha2(c) for c in unique_countries}
            df["country_code"] = df["conn_country"].map(country_map)

        # Standardize booleans if needed
        for col in ["shuffle", "skipped"]:
            if col in df.columns:
                df[col] = df[col].astype(bool)

        return df

    def load_full(self, enrich: bool = True, nrows: Optional[int] = None) -> pd.DataFrame:
        """Load the full historical Spotify dataset (dataset_full.csv)."""
        return self.read("dataset_full.csv", enrich=enrich, nrows=nrows)

    def load_vis(self, enrich: bool = True, nrows: Optional[int] = None) -> pd.DataFrame:
        """Load the visualization-ready 1-week dataset with macro-genres (dataset_vis.csv)."""
        return self.read("dataset_vis.csv", enrich=enrich, nrows=nrows)

    def load_last_week(self, enrich: bool = True, nrows: Optional[int] = None) -> pd.DataFrame:
        """Load the last week raw dataset (dataset_last_week_alfio_cardillo.csv)."""
        return self.read("dataset_last_week_alfio_cardillo.csv", enrich=enrich, nrows=nrows)


# Module-level singleton and convenience functions
default_reader = SpotifyDatasetReader()


def load_dataset(
    filename_or_path: Union[str, Path], enrich: bool = True, nrows: Optional[int] = None
) -> pd.DataFrame:
    """Load any dataset by filename in data/ or path."""
    return default_reader.read(filename_or_path, enrich=enrich, nrows=nrows)


def load_full(enrich: bool = True, nrows: Optional[int] = None) -> pd.DataFrame:
    """Load the full historical dataset (dataset_full.csv)."""
    return default_reader.load_full(enrich=enrich, nrows=nrows)


def load_vis(enrich: bool = True, nrows: Optional[int] = None) -> pd.DataFrame:
    """Load the 1-week visualization dataset (dataset_vis.csv)."""
    return default_reader.load_vis(enrich=enrich, nrows=nrows)


def load_last_week(enrich: bool = True, nrows: Optional[int] = None) -> pd.DataFrame:
    """Load the 1-week raw dataset (dataset_last_week_alfio_cardillo.csv)."""
    return default_reader.load_last_week(enrich=enrich, nrows=nrows)


def explode_genres(df: pd.DataFrame, genre_col: str = "genres") -> pd.DataFrame:
    """
    Expand comma-separated genre strings into individual rows for genre-level analysis.
    Works for datasets that have a multi-genre column (e.g. dataset_full).
    """
    if genre_col not in df.columns:
        raise ValueError(f"Column '{genre_col}' not found in DataFrame.")

    subset = df.dropna(subset=[genre_col]).copy()
    subset["genre_item"] = subset[genre_col].astype(str).str.split(r",\s*")
    exploded = subset.explode("genre_item")
    exploded["genre_item"] = exploded["genre_item"].str.strip()
    return exploded[exploded["genre_item"] != ""]
