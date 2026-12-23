import csv

from pop_off_queens.config import COMPONENTS, load_config


def test_peer_set_and_weights():
    config = load_config()
    assert config.artist("camila_cabello").role == "peer"
    assert len(config.artists) == 35
    assert {artist.artist_key for artist in config.artists} == {
        "camila_cabello",
        "sabrina_carpenter",
        "dua_lipa",
        "billie_eilish",
        "olivia_rodrigo",
        "tate_mcrae",
        "chappell_roan",
        "taylor_swift",
        "ariana_grande",
        "adele",
        "selena_gomez",
        "julia_michaels",
        "addison_rae",
        "zara_larsson",
        "miley_cyrus",
        "adela",
        "katseye",
        "raye",
        "olivia_dean",
        "sienna_spiro",
        "jade",
        "tyla",
        "doja_cat",
        "doechii",
        "megan_thee_stallion",
        "ella_langley",
        "kehlani",
        "mariah_carey",
        "sza",
        "kelly_clarkson",
        "rihanna",
        "ashe",
        "demi_lovato",
        "charli_xcx",
        "lana_del_rey",
    }
    assert config.artist("ashe").name == "Ashe"
    demi = config.artist("demi_lovato")
    assert demi.name == "Demi Lovato"
    assert demi.role == "peer"
    assert demi.release.phrases == ("love controller",)
    assert demi.kworb_youtube_slug == "demilovato"
    charli = config.artist("charli_xcx")
    assert charli.name == "Charli XCX"
    assert charli.role == "peer"
    assert charli.release.phrases == ("card declined",)
    assert charli.kworb_youtube_slug == "charlixcx"
    lana = config.artist("lana_del_rey")
    assert lana.name == "Lana Del Rey"
    assert lana.role == "peer"
    assert lana.release.phrases == ("first light",)
    assert lana.kworb_youtube_slug == "lanadelrey"
    chappell = config.artist("chappell_roan")
    assert chappell.kworb_youtube_slug is None
    addison = config.artist("addison_rae")
    assert addison.kworb_youtube_slug is None
    assert addison.name == "Addison Rae"
    assert config.artist("zara_larsson").name == "Zara Larsson"
    assert config.artist("adele").name == "Adele"
    seed = config.root / "dbt" / "seeds" / "index_weights.csv"
    rows = list(csv.DictReader(seed.open()))
    for scheme, weights in config.schemes.items():
        assert abs(sum(weights.values()) - 1) < 1e-9
        for component in COMPONENTS:
            match = next(
                row for row in rows if row["scheme"] == scheme and row["component"] == component
            )
            assert abs(float(match["weight"]) - weights[component]) < 1e-9
