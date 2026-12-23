from csv import DictReader
from pathlib import Path
from random import choice, randint, sample

from dash import html


LYRIC_CATALOG = Path(__file__).resolve().parents[1] / "data" / "background-lyrics.csv"
PHRASES_PER_PAGE = 20
# Letter fill, inner outline, outer rim.
PALETTES = (
    ("#ffdf55", "#332408", "#ffbd27"),
    ("#fff4ee", "#8d2346", "#fc92ad"),
    ("#f0fcff", "#24588d", "#63c0fc"),
    ("#39254e", "#c2a8f4", "#e9d8ff"),
    ("#143622", "#c0f7ce", "#22d563"),
    ("#fff6d8", "#ad461f", "#ff9b60"),
)


def lyric_sticker(phrase: str) -> html.Span:
    fill, outline, rim = choice(PALETTES)
    duration = randint(56, 96)
    stretch = randint(66, 122)
    # Estimate the longest word's width so it can stay together on small screens.
    longest_word = max(map(len, phrase.split()))
    word_width_em = round(longest_word * (0.25 + 0.0053 * stretch), 2)
    return html.Span(
        phrase,
        className="lyric-sticker",
        style={
            "--lyric-fill": fill,
            "--lyric-outline": outline,
            "--lyric-rim": rim,
            "--lyric-scale": randint(80, 120) / 100,
            "--lyric-width": f"{randint(168, 250)}px",
            "--lyric-stretch": f"{stretch}%",
            "--lyric-word-em": word_width_em,
            "--lyric-weight": randint(770, 900),
            "--lyric-style": choice(("normal", "italic")),
            "--lyric-case": choice(("none", "uppercase")),
            "--lyric-angle": f"{randint(-11, 11)}deg",
            "--lyric-travel-x": f"{choice((-1, 1)) * randint(24, 58)}px",
            "--lyric-travel-y": f"{choice((-1, 1)) * randint(16, 43)}px",
            "--lyric-duration": f"{duration}s",
            "--lyric-delay": f"{-randint(0, duration)}s",
        },
        **{"data-phrase": phrase},
    )


def lyric_background(refresh_count: int = 0) -> html.Div | None:
    try:
        with LYRIC_CATALOG.open(encoding="utf-8-sig", newline="") as catalog:
            phrases = list(dict.fromkeys(
                phrase for row in DictReader(catalog) if (phrase := (row.get("excerpt") or "").strip())
            ))
    except FileNotFoundError:
        return None

    if not phrases:
        return None

    selected = sample(phrases, min(PHRASES_PER_PAGE, len(phrases)))
    return html.Div(
        [lyric_sticker(phrase) for phrase in selected],
        className="lyric-background",
        **{"aria-hidden": "true", "data-refresh": refresh_count},
    )
