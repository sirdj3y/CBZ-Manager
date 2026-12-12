"""Éventail des cartes de série (issue #20) : couvertures d'autres albums exposées par /api/series."""
from backend.routers.library import _preview_number_key


def test_ordre_numerique_des_tomes():
    numbers = ["10", "2", "HS1", None, "1.5", "1"]
    assert sorted(numbers, key=_preview_number_key) == ["1", "1.5", "2", "10", None, "HS1"]


def test_couvertures_d_apercu(scanned):
    client = scanned
    series = {s["name"]: s for s in client.get("/api/series").json()}
    akira = series["Akira"]
    # Deux albums : la couverture principale (T01) n'est pas répétée, il reste T02.
    assert len(akira["preview_covers"]) == 1
    assert akira["preview_covers"][0] != akira["cover_url"]
    assert akira["preview_covers"][0].startswith("/api/covers/")
    # Série à un seul album : pas d'éventail.
    assert series["Blacksad"]["preview_covers"] == []
