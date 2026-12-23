from datetime import date, datetime, timezone

import pytest

from pop_off_queens.config import load_config
from pop_off_queens.tiktok import (
    _request_count,
    likes_from_embed,
    load_sound_rows,
    qualifies,
    read_sounds,
    video_count_for_sound,
    window_start,
)


def test_four_month_window_keeps_an_august_month_and_drops_july():
    snapshot = date(2026, 12, 10)
    assert window_start(snapshot) == date(2026, 8, 10)
    assert qualifies(date(2026, 8, 10), "day", snapshot)
    assert not qualifies(date(2026, 8, 9), "day", snapshot)
    assert qualifies(date(2026, 10, 31), "chart_week", snapshot)
    assert qualifies(date(2026, 8, 1), "month", snapshot)
    assert not qualifies(date(2026, 7, 1), "month", snapshot)
    assert qualifies(date(2026, 11, 1), "month", snapshot)
    assert not qualifies(date(2026, 11, 20), "unknown", snapshot)
    assert not qualifies(None, "day", snapshot)
    assert window_start(date(2026, 4, 30)) == date(2025, 12, 30)


def test_current_file_keeps_only_the_recent_singles():
    config = load_config()
    rows = load_sound_rows(config, date(2026, 12, 10), datetime.now(timezone.utc), "run")
    by_artist: dict[str, list[str]] = {}
    for row in rows:
        by_artist.setdefault(row[1], []).append(row[2])
        assert row[8] is None
    assert set(by_artist) == {
        "camila_cabello",
        "dua_lipa",
        "olivia_rodrigo",
        "tate_mcrae",
        "taylor_swift",
        "miley_cyrus",
        "katseye",
        "sienna_spiro",
        "jade",
        "adela",
        "lana_del_rey",
    }
    assert by_artist["camila_cabello"] == ["Sweet Like Candy"]
    assert by_artist["dua_lipa"] == ["Go Easy"]
    assert by_artist["tate_mcrae"] == ["Housewife"]
    assert by_artist["taylor_swift"] == ["Patient Zero"]
    assert by_artist["miley_cyrus"] == ["Bass Persuades"]
    assert by_artist["katseye"] == ["Unloveu"]
    assert by_artist["sienna_spiro"] == ["The End Of The World"]
    assert by_artist["jade"] == ["Into The Deep (Seas Cry)"]
    assert by_artist["adela"] == ["Nicole Kidman"]
    assert by_artist["lana_del_rey"] == ["Calico Christmas"]
    assert by_artist["olivia_rodrigo"] == ["expectations", "take me home (4 christmas)"]
    candy = next(row for row in rows if row[2] == "Sweet Like Candy")
    assert candy[5] == "7709580070379456518"
    assert candy[10].startswith("https://www.tiktok.com/music/")
    expectations = next(row for row in rows if row[2] == "expectations")
    assert expectations[5] == "7696706306795063348"
    nicole = next(row for row in rows if row[2] == "Nicole Kidman")
    assert nicole[5] == "7680715246777501713"
    calico = next(row for row in rows if row[2] == "Calico Christmas")
    assert calico[5] == "7715135582930995201"


def test_only_the_configured_sound_id_counts():
    payload = {
        "status_code": 0,
        "data": [
            {"music_info": {"id_str": "1", "title": "Go Easy", "user_count": 4270}},
            {"music_info": {"id_str": "2", "title": "Go Easy (from GTAVI: The Album)", "user_count": 3885}},
        ],
    }
    assert video_count_for_sound(payload, "1") == 4270
    assert video_count_for_sound(payload, "2") == 3885
    assert video_count_for_sound(payload, "missing") is None


def test_a_song_ages_out_of_a_later_snapshot():
    config = load_config()
    rows = load_sound_rows(config, date(2027, 4, 5), datetime.now(timezone.utc), "run")
    assert rows == []


def test_a_count_without_a_read_date_is_rejected(tmp_path):
    config = load_config()
    path = tmp_path / "tiktok_sounds.yml"
    path.write_text(
        """
sounds:
  - artist_key: camila_cabello
    title: Sweet Like Candy
    released_on: "2026-11-20"
    date_precision: day
    sound_url: https://www.tiktok.com/music/Sweet-Like-Candy-7709580070379456518
    video_count: 1051
""",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="video_count and counted_on"):
        read_sounds(path, config)


def test_sound_lookup_pages_until_the_configured_id():
    class Response:
        def __init__(self, payload):
            self.status_code = 200
            self.text = "ok"
            self._payload = payload

        def json(self):
            return self._payload

    class Session:
        def __init__(self):
            self.offsets = []

        def get(self, url, params, timeout):
            self.offsets.append(params["offset"])
            if params["offset"] == "0":
                return Response(
                    {
                        "status_code": 0,
                        "has_more": True,
                        "cursor": 20,
                        "data": [{"music_info": {"id_str": "other", "title": "Unloveu", "user_count": 9}}],
                    }
                )
            return Response(
                {
                    "status_code": 0,
                    "has_more": False,
                    "data": [{"music_info": {"id_str": "7672963994894206977", "title": "Unloveu", "user_count": 33123}}],
                }
            )

    session = Session()
    assert _request_count(session, "7672963994894206977", "Unloveu", "KATSEYE") == 33123
    assert session.offsets == ["0", "20"]


def test_profile_likes_stay_on_the_named_handle():
    html = (
        '"uniqueId":"someoneelse","verified":true,"heartCount":10'
        '"uniqueId":"oliviarodrigo","verified":false,"followerCount":225,"heartCount":1'
        '"uniqueId":"taylorswift","verified":true,"followerCount":33300000,"heartCount":279900000'
    )
    assert likes_from_embed(html, "taylorswift") == 279900000
    assert likes_from_embed(html, "oliviarodrigo") is None
    assert likes_from_embed(html, "arianagrande") is None
