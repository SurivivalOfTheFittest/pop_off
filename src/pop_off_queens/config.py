"""Load and check the peer set and the weight schemes."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

COMPONENTS = (
    "consumption",
    "momentum",
    "intensity",
    "release_heat",
    "catalogue",
    "social_heat",
)
SPOTIFY_ID_LENGTH = 22


@dataclass(frozen=True)
class Release:
    title: str
    released_on: date | None
    date_precision: str
    phrases: tuple[str, ...]
    note: str


@dataclass(frozen=True)
class Artist:
    artist_key: str
    name: str
    role: str
    spotify_artist_id: str
    kworb_youtube_slug: str | None
    youtube_handle: str | None
    release: Release

    @property
    def songs_url(self) -> str:
        return f"https://kworb.net/spotify/artist/{self.spotify_artist_id}_songs.html"

    @property
    def youtube_url(self) -> str | None:
        if not self.kworb_youtube_slug:
            return None
        return f"https://kworb.net/youtube/artist/{self.kworb_youtube_slug}.html"


@dataclass(frozen=True)
class Config:
    root: Path
    peer_set_name: str
    artists: tuple[Artist, ...]
    schemes: dict[str, dict[str, float]]

    def artist(self, artist_key: str) -> Artist:
        for artist in self.artists:
            if artist.artist_key == artist_key:
                return artist
        raise KeyError(artist_key)


def project_root() -> Path:
    import os

    env = os.environ.get("POP_OFF_QUEENS_ROOT")
    if env:
        return Path(env).resolve()
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "config" / "artists.yml").exists():
            return parent
    raise FileNotFoundError("config/artists.yml not found from the package path")


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(str(value))


def load_config(root: Path | None = None) -> Config:
    root = (root or project_root()).resolve()
    raw = yaml.safe_load((root / "config" / "artists.yml").read_text())
    weights = yaml.safe_load((root / "config" / "weights.yml").read_text())
    artists: list[Artist] = []
    for row in raw["artists"]:
        release = row["latest_release"]
        phrases = tuple(str(item).casefold().strip() for item in release["title_contains"])
        if not phrases or any(not phrase for phrase in phrases):
            raise ValueError(f"{row['artist_key']} has an empty frontline phrase")
        spotify_id = str(row["spotify_artist_id"])
        if len(spotify_id) != SPOTIFY_ID_LENGTH:
            raise ValueError(f"{row['artist_key']} has a bad Spotify id: {spotify_id}")
        slug = row.get("kworb_youtube_slug") or None
        handle = row.get("youtube_handle") or None
        artists.append(
            Artist(
                artist_key=row["artist_key"],
                name=row["name"],
                role=row["role"],
                spotify_artist_id=spotify_id,
                kworb_youtube_slug=slug,
                youtube_handle=handle,
                release=Release(
                    title=release["title"],
                    released_on=_parse_date(release.get("released_on")),
                    date_precision=str(release.get("date_precision") or "unknown"),
                    phrases=phrases,
                    note=str(release.get("note") or "").strip(),
                ),
            )
        )
    keys = [artist.artist_key for artist in artists]
    if len(keys) != len(set(keys)):
        raise ValueError("artist_key values must be unique")
    schemes: dict[str, dict[str, float]] = {}
    for name, spec in weights["schemes"].items():
        component_weights = {key: float(value) for key, value in spec["weights"].items()}
        unknown = set(component_weights) - set(COMPONENTS)
        if unknown or set(component_weights) != set(COMPONENTS):
            raise ValueError(f"scheme {name} must weight exactly {COMPONENTS}")
        total = sum(component_weights.values())
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"scheme {name} weights sum to {total}, not 1")
        schemes[name] = component_weights
    if "primary" not in schemes or "equal" not in schemes:
        raise ValueError("weights.yml needs a primary scheme and an equal scheme")
    return Config(
        root=root,
        peer_set_name=raw["peer_set_name"],
        artists=tuple(artists),
        schemes=schemes,
    )


def write_weight_seed(config: Config) -> Path:
    """Keep the dbt seed aligned with config/weights.yml."""
    path = config.root / "dbt" / "seeds" / "index_weights.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["scheme", "component", "weight"])
        for scheme, weights in config.schemes.items():
            for component in COMPONENTS:
                writer.writerow([scheme, component, weights[component]])
    return path
