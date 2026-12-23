from pop_off_queens.parse_kworb import (
    ParseError,
    parse_int,
    parse_listener_rows,
    parse_songs_page,
    parse_youtube_page,
    title_is_frontline,
)

SONGS = """
Last updated: 2026/12/01
<table><tbody>
<tr><td class="text">Streams</td><td>22,000</td><td class="smaller">12,000</td><td class="smaller">6,000</td><td class="smaller">9,000</td></tr>
<tr><td class="text">Daily</td><td>10</td><td class="smaller">8</td><td class="smaller">7</td><td class="smaller">2</td></tr>
<tr><td class="text">Tracks</td><td>3</td><td class="smaller">2</td><td class="smaller">1</td><td class="smaller">1</td></tr>
</tbody></table>
<table>
<tr><td class="text"><div>* <a href="https://open.spotify.com/track/3BVgrFWuH01GmCUy9Y2EE8" target="_blank">Señorita</a></div></td><td>3,485</td><td>4</td></tr>
<tr><td class="text"><div><a href="https://open.spotify.com/track/abc123" target="_blank">Sweet Like Candy</a></div></td><td>10</td><td></td></tr>
<tr><td class="text"><div><a href="https://open.spotify.com/track/6Hdc3IQeyCxG5d14uAcwQW" target="_blank">u + me = <3</a></div></td><td>189</td><td>1</td></tr>
</table>
"""

LISTENERS = """
<tr><td>79</td><td class="text"><div><a href="artist/4nDoRrQiYLoBzwC5BhVJzF_songs.html">Camila Cabello</a></div></td><td>47,052,854</td><td>123,614</td><td>57</td><td class="smaller">49,559,592</td></tr>
<tr><td>28</td><td class="text"><div><a href="artist/6M2wZ9GZgrQXHCFfjv46we_songs.html">Dua Lipa</a></div></td><td>69,089,548</td><td>-52,678</td><td>3</td><td class="smaller">78,673,675</td></tr>
<tr><td>108</td><td class="text"><div><a href="artist/6P5NO5hzJbuOqSdyPB7SJM_songs.html">Ashe</a></div></td><td>42,490,185</td><td>215,805</td><td class="newp">108</td><td class="smaller newp">42,490,185</td></tr>
"""

YOUTUBE = """
<table><tr><td class="nobg">Total views:</td><td class="nobg">6,708,265,208</td></tr>
<tr><td class="nobg">Current daily avg:</td><td class="nobg">858,063</td></tr></table>
<table>
<tr><td class="text"><div><a href="../video/HCjNJDNzw8Y.html">Camila Cabello - Havana</a></div></td><td>2,089,232,135</td>
<td>106,632</td>
<td>2017/08</td></tr>
<tr><td class="text"><div>* <a href="../video/Pkh8UtuejGw.html">Shawn Mendes, Camila Cabello - Señorita</a></div></td><td>10</td>
<td>5</td>
<td>2019/06</td></tr>
</table>
"""


def test_songs_page_counts_features_and_frontline():
    page = parse_songs_page(SONGS)
    assert page.last_updated.isoformat() == "2026-12-01"
    assert page.streams_daily == 10
    assert page.tracks_total == 3
    assert [track.title for track in page.tracks] == ["Señorita", "Sweet Like Candy", "u + me = <3"]
    assert page.tracks[0].is_feature is True
    assert page.tracks[1].is_feature is False
    assert page.tracks[0].streams_daily == 4
    assert page.tracks[1].streams_daily == 0


def test_listener_delta_can_be_negative():
    rows = parse_listener_rows(LISTENERS)
    assert rows["4nDoRrQiYLoBzwC5BhVJzF"].monthly_listeners == 47052854
    assert rows["6M2wZ9GZgrQXHCFfjv46we"].listeners_daily_change == -52678
    assert rows["6P5NO5hzJbuOqSdyPB7SJM"].name == "Ashe"
    assert rows["6P5NO5hzJbuOqSdyPB7SJM"].peak_rank == 108


def test_youtube_header_and_feature_video():
    page = parse_youtube_page(YOUTUBE)
    assert page.views_total == 6708265208
    assert page.daily_avg == 858063
    assert page.videos[1].is_feature is True
    assert page.videos[0].published_ym == "2017/08"


def test_frontline_phrases_are_specific():
    assert title_is_frontline("Sweet Like Candy", ("sweet like candy",))
    assert title_is_frontline("Go Easy (from GTAVI: The Album)", ("go easy",))
    assert title_is_frontline("take me home (4 christmas)", ("take me home (4 christmas)",))
    assert not title_is_frontline("ballad of a homeschooled girl", ("take me home (4 christmas)",))
    assert title_is_frontline("BIRDS OF A FEATHER", ("birds of a feather",))


def test_kworb_song_table_cap_is_not_a_partial_fetch():
    row = (
        '<tr><td class="text"><div><a href="https://open.spotify.com/track/abc" '
        'target="_blank">Song</a></div></td><td>10</td><td>1</td></tr>'
    )
    html = f"""
    Last updated: 2026/12/03
    <table><tbody>
    <tr><td class="text">Streams</td><td>100</td><td>100</td><td>100</td><td>0</td></tr>
    <tr><td class="text">Daily</td><td>500</td><td>500</td><td>500</td><td>0</td></tr>
    <tr><td class="text">Tracks</td><td>672</td><td>672</td><td>672</td><td>0</td></tr>
    </tbody></table>
    <table>{row * 500}</table>
    """
    page = parse_songs_page(html)
    assert page.tracks_total == 672
    assert len(page.tracks) == 500
    assert page.streams_daily == 500


def test_a_short_table_still_fails_the_count_check():
    row = (
        '<tr><td class="text"><div><a href="https://open.spotify.com/track/abc" '
        'target="_blank">Song</a></div></td><td>10</td><td>1</td></tr>'
    )
    html = f"""
    Last updated: 2026/12/03
    <table><tbody>
    <tr><td class="text">Streams</td><td>100</td><td>100</td><td>100</td><td>0</td></tr>
    <tr><td class="text">Daily</td><td>10</td><td>10</td><td>10</td><td>0</td></tr>
    <tr><td class="text">Tracks</td><td>4</td><td>4</td><td>4</td><td>0</td></tr>
    </tbody></table>
    <table>{row * 3}</table>
    """
    try:
        parse_songs_page(html)
    except ParseError as exc:
        assert "parsed 3 tracks" in str(exc)
    else:
        raise AssertionError("a short table should not parse")


def test_parse_int_strips_commas():
    assert parse_int("1,234") == 1234
    assert parse_int("-98,160") == -98160
