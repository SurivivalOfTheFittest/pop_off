from datetime import date

from pop_off_queens.frontline import (
    CatalogTrack,
    SpotifyLookup,
    _discard_spotify_cache,
    choose_frontline,
    core_title,
)

PEER = "peer"
OTHER = "other"


def track(
    title,
    released,
    *,
    group="single",
    artists=(PEER,),
    album_artists=(PEER,),
    album=None,
    disc=1,
    number=1,
    precision="day",
):
    return CatalogTrack(
        title=title,
        released_on=date.fromisoformat(released),
        precision=precision,
        album_name=album or title,
        album_group=group,
        album_artist_ids=album_artists,
        artist_ids=artists,
        disc=disc,
        track_number=number,
    )


def test_a_later_copy_of_an_older_title_is_not_the_single():
    choice = choose_frontline(
        PEER,
        [
            track("All I Want for Christmas Is You", "1994-11-01", group="album", album="Merry Christmas"),
            track("All I Want for Christmas Is You", "2026-11-27"),
            track("Here For It All", "2025-09-26", group="album", album="Here For It All"),
        ],
        ["All I Want for Christmas Is You", "Here For It All", "Loverboy"],
    )
    assert choice is not None
    assert choice.phrase == "here for it all"
    assert choice.released_on == date(2025, 9, 26)


def test_a_remix_live_or_demo_is_not_a_new_song():
    choice = choose_frontline(
        PEER,
        [
            track("Loverboy", "2001-08-01", group="album", album="Glitter"),
            track("Loverboy (Remix)", "2026-10-16"),
            track("Cold Blooded (Demo)", "2026-10-23"),
            track("Intro (Tour)", "2026-04-24"),
            track("One Night (Live)", "2026-11-02"),
            track("Bass Persuades", "2026-09-03"),
        ],
        ["Loverboy", "Loverboy - Remix", "Cold Blooded", "Intro (Tour)", "One Night", "Bass Persuades"],
    )
    assert choice is not None
    assert choice.phrase == "bass persuades"


def test_a_feature_is_skipped_and_a_lead_credit_on_someone_elses_album_counts():
    choice = choose_frontline(
        PEER,
        [
            track("Guest Spot", "2026-12-01", group="appears_on", artists=(OTHER, PEER), album_artists=(OTHER,)),
            track("Older Lead", "2024-01-01"),
            track(
                "Sweet Like Candy",
                "2026-11-20",
                group="appears_on",
                artists=(PEER, OTHER),
                album_artists=(OTHER,),
                album="The Soundtrack",
            ),
        ],
        ["Guest Spot", "Older Lead", "Sweet Like Candy"],
    )
    assert choice is not None
    assert choice.phrase == "sweet like candy"
    assert choice.released_on == date(2026, 11, 20)


def test_a_song_missing_from_kworb_is_skipped():
    choice = choose_frontline(
        PEER,
        [
            track("Brand New", "2026-12-11"),
            track("On The Page", "2026-11-01"),
        ],
        ["On The Page", "Older Hit"],
    )
    assert choice is not None
    assert choice.phrase == "on the page"


def test_the_phrase_does_not_swallow_a_different_song():
    choice = choose_frontline(
        PEER,
        [track("Is It Love", "2026-06-18"), track("Water", "2023-07-28")],
        ["IS IT LOVE", "is it cool?", "Water"],
    )
    assert choice is not None
    assert choice.phrase == "is it love"
    assert "is it cool?" not in choice.phrase


def test_same_day_album_prefers_the_title_track_then_the_single():
    album_day = "2025-09-26"
    choice = choose_frontline(
        PEER,
        [
            track("Man I Need", "2025-08-15"),
            track("Opening", album_day, group="album", album="The Art of Loving", number=1),
            track("Baby Steps", album_day, group="album", album="The Art of Loving", number=4),
            track("The Art of Loving", album_day, group="album", album="The Art of Loving", number=9),
        ],
        ["Man I Need", "Opening", "Baby Steps", "The Art of Loving"],
    )
    assert choice is not None
    assert choice.phrase == "the art of loving"


def test_core_title_drops_a_featured_credit_and_punctuation():
    assert core_title("girl, get up. (feat. Someone)") == "girl get up"


def test_spotify_lookup_keeps_payloads_in_memory_then_discards_them():
    lookup = SpotifyLookup("token")
    lookup._payloads["https://api.spotify.com/v1/search"] = {"tracks": {"items": []}}
    assert lookup._payloads
    lookup.discard()
    assert lookup._payloads == {}
    assert lookup.token == ""


def test_leftover_spotify_cache_is_removed(tmp_path):
    cache = tmp_path / "spotify"
    cache.mkdir()
    (cache / "day.json").write_text("{}", encoding="utf-8")
    _discard_spotify_cache(cache)
    assert not cache.exists()
