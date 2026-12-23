"""Refresh the MusicBrainz catalog snapshot for the concert shortlist."""

import json
import os
from datetime import date
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from components.concert_shortlist import CATALOG_PATH

ARTISTS = {
    "Bad Bunny": "89aa5ecb-59ad-46f5-b3eb-2d424e941f19",
    "Ozuna": "f2651b63-a44d-4d1d-ba64-d981d971ecd1",
    "Anuel AA": "87a75fc3-59e7-4598-925c-8e230bce5db9",
    "J Balvin": "5bdeb32d-56a5-4b6d-a768-264101fa0a0a",
    "Quevedo": "ef9bb29f-f466-4e28-8064-32558f4bb2df",
    "SAIKO": "d640938c-84d2-40ed-97ed-9bf2963991cf",
    "Stadio": "b0f31d7e-684e-4c2f-86ca-a9f5a6784d3f",
    "JHAYCO": "2b67658e-429f-425a-adf5-345b13112fc1",
    "Mora": "f85f6e24-192b-4fa0-9b38-0aff4a396302",
    "Romeo Santos": "35f343df-3b87-4475-b0e4-d2ba5cc26eea",
    "Tainy": "7e92584c-ca97-48bf-8a12-0327db0f6ac8",
    "Eladio Carrion": "239e3283-3b23-4606-8c3b-b5c3bd80313d",
    "Rauw Alejandro": "197b70c7-8910-4030-ad03-632d82aa40e3",
    "Daddy Yankee": "2f522f5c-111c-4ce8-8bd0-d82e97c227ad",
    "6ix9ine": "2282c539-05a2-477c-82b7-fe40798d37f3",
    "Nicky Jam": "c458e9dc-e0d5-45ea-9e83-f9d0395f030d",
    "LIBERATO": "04556f2a-a4d0-4d8e-891c-107afb47b3b6",
    "Duki": "44869536-0262-4f22-9c23-b4821c13cd97",
    "Capo Plaza": "8f7dfba6-e258-4db2-a5c2-c998a02438af",
    "Geolier": "07455cec-07ae-4e0c-aec5-d74d9ed33cd4",
}
CACHE = Path(__file__).with_name("data") / "musicbrainz-cache" / date.today().isoformat()
EXCLUDED_TYPES = {"Compilation", "Live", "Remix", "Demo", "DJ-mix", "Interview", "Spokenword"}


def release_page(artist_id: str, offset: int) -> dict:
    cache = CACHE / f"{artist_id}-{offset}.json"
    if cache.is_file():
        return json.loads(cache.read_text(encoding="utf-8"))

    params = urlencode({
        "artist": artist_id,
        "status": "official",
        "type": "album|single|ep",
        "inc": "recordings+release-groups+artist-credits",
        "limit": 100,
        "offset": offset,
        "fmt": "json",
    })
    request = Request(
        f"https://musicbrainz.org/ws/2/release?{params}",
        headers={
            "User-Agent": os.environ.get(
                "MUSICBRAINZ_USER_AGENT", "Spotidash/0.1 (non-commercial visual analytics coursework)"
            )
        },
    )
    for delay in (1.2, 4, 12, 24):
        sleep(delay)
        try:
            with urlopen(request, timeout=40) as response:
                page = json.load(response)
            break
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504} or delay == 24:
                raise
            retry_after = error.headers.get("Retry-After", "")
            if retry_after.isdigit():
                sleep(min(int(retry_after), 60))
        except (URLError, TimeoutError):
            if delay == 24:
                raise

    pending = cache.with_suffix(".tmp")
    pending.write_text(json.dumps(page, ensure_ascii=False), encoding="utf-8")
    pending.replace(cache)
    return page


def artist_catalog(artist_id: str) -> dict:
    recordings = {}
    offset = 0
    while True:
        page = release_page(artist_id, offset)
        for release in page["releases"]:
            group = release["release-group"]
            if EXCLUDED_TYPES.intersection(group["secondary-types"]):
                continue
            for medium in release["media"]:
                for track in medium.get("tracks", []):
                    recording = track["recording"]
                    credits = track.get("artist-credit") or recording.get("artist-credit", [])
                    if recording["video"] or not any(c["artist"]["id"] == artist_id for c in credits):
                        continue
                    entry = recordings.setdefault(recording["id"], {"titles": set(), "albums": set()})
                    entry["titles"].update((recording["title"], track["title"]))
                    entry["albums"].update((release["title"], group["title"]))

        offset += len(page["releases"])
        if offset >= page["release-count"]:
            break
        if not page["releases"]:
            raise RuntimeError(f"Incomplete MusicBrainz results for {artist_id}")

    return {
        recording_id: {key: sorted(values) for key, values in entry.items()}
        for recording_id, entry in sorted(recordings.items())
    }


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    catalog = {}
    for artist, artist_id in ARTISTS.items():
        recordings = artist_catalog(artist_id)
        catalog[artist] = {"artist_id": artist_id, "recordings": recordings}
        print(f"{artist}: {len(recordings)} recordings", flush=True)

    CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    snapshot = CATALOG_PATH.with_suffix(".tmp")
    snapshot.write_text(json.dumps(catalog, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    snapshot.replace(CATALOG_PATH)


if __name__ == "__main__":
    main()
