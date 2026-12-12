"""Favoris personnels : séries et albums, propres à chaque compte."""
import os
import sqlite3

from fastapi.testclient import TestClient

from conftest import MEDIA, make_cbz

PASSWORD = "mot-de-passe-favoris"


def _count(sql, *args):
    con = sqlite3.connect(os.environ["DB_PATH"])
    try:
        return con.execute(sql, args).fetchone()[0]
    finally:
        con.close()


def _ids(client):
    series = client.get("/api/series").json()
    tomes = client.get("/api/tomes").json()
    return [s["id"] for s in series], [t["id"] for t in tomes]


def test_ajout_retrait_et_ordre(scanned):
    series_ids, tome_ids = _ids(scanned)
    assert len(series_ids) >= 2
    a, b = series_ids[:2]
    assert scanned.get("/api/favorites").json() == {"series_ids": [], "tome_ids": []}

    assert scanned.put(f"/api/favorites/series/{a}").status_code == 200
    assert scanned.put(f"/api/favorites/series/{b}").status_code == 200
    assert scanned.put(f"/api/favorites/series/{a}").status_code == 200  # idempotent
    assert scanned.put(f"/api/favorites/tomes/{tome_ids[0]}").status_code == 200
    fav = scanned.get("/api/favorites").json()
    assert fav == {"series_ids": [a, b], "tome_ids": [tome_ids[0]]}

    assert scanned.patch("/api/favorites/series/order", json={"series_ids": [b, a]}).status_code == 200
    assert scanned.get("/api/favorites").json()["series_ids"] == [b, a]

    assert scanned.delete(f"/api/favorites/series/{b}").status_code == 200
    assert scanned.delete(f"/api/favorites/tomes/{tome_ids[0]}").status_code == 200
    assert scanned.get("/api/favorites").json() == {"series_ids": [a], "tome_ids": []}
    scanned.delete(f"/api/favorites/series/{a}")


def test_introuvable(scanned):
    assert scanned.put("/api/favorites/series/99999").status_code == 404
    assert scanned.put("/api/favorites/tomes/99999").status_code == 404


def test_favoris_propres_a_chaque_compte(scanned):
    series_ids, _ = _ids(scanned)
    r = scanned.post("/api/users", json={"username": "fan", "is_admin": True, "password": PASSWORD})
    assert r.status_code == 200, r.text
    fan = TestClient(scanned.app)
    assert fan.post("/api/auth/login", json={"username": "fan", "password": PASSWORD}).status_code == 200
    fan.put("/api/auth/credentials", json={"current_password": PASSWORD, "new_password": PASSWORD + "-2"})

    assert fan.put(f"/api/favorites/series/{series_ids[0]}").status_code == 200
    assert fan.get("/api/favorites").json()["series_ids"] == [series_ids[0]]
    assert scanned.get("/api/favorites").json()["series_ids"] == []

    # Supprimer le compte supprime ses favoris
    user_id = _count("select id from users where username = 'fan'")
    assert scanned.delete(f"/api/users/{user_id}").status_code == 200
    assert _count("select count(*) from user_favorites where user_id = ?", user_id) == 0


def test_supprimer_album_et_serie_supprime_les_favoris(scanned):
    make_cbz(MEDIA / "Fav a supprimer" / "Fav a supprimer - T01 - Un.cbz")
    make_cbz(MEDIA / "Fav a supprimer" / "Fav a supprimer - T02 - Deux.cbz")
    scanned.post("/api/scan")
    sid = next(s["id"] for s in scanned.get("/api/series").json() if s["name"] == "Fav a supprimer")
    t1, t2 = [t["id"] for t in scanned.get(f"/api/series/{sid}").json()["tomes"]]
    scanned.put(f"/api/favorites/series/{sid}")
    scanned.put(f"/api/favorites/tomes/{t1}")
    scanned.put(f"/api/favorites/tomes/{t2}")

    assert scanned.delete(f"/api/tomes/{t1}/file").status_code == 200
    assert _count("select count(*) from user_favorites where tome_id = ?", t1) == 0
    assert _count("select count(*) from user_favorites where tome_id = ?", t2) == 1

    assert scanned.delete(f"/api/tomes/{t2}/file").status_code == 200
    # Série vidée : selon le flux, elle peut subsister ou disparaître ; si elle est supprimée,
    # son favori doit partir avec elle.
    if _count("select count(*) from series where id = ?", sid) == 0:
        assert _count("select count(*) from user_favorites where series_id = ?", sid) == 0
    else:
        scanned.delete(f"/api/favorites/series/{sid}")


def test_smart_list_favoris(scanned):
    series_ids, tome_ids = _ids(scanned)
    fields = {(f["source"], f["field"]) for f in scanned.get("/api/smart-lists/fields").json()}
    assert ("file", "favorite") in fields and ("series", "favorite") in fields

    tome = scanned.get(f"/api/tomes/{tome_ids[0]}").json()
    scanned.put(f"/api/favorites/tomes/{tome_ids[0]}")
    r = scanned.post("/api/smart-lists", json={"name": "Albums favoris", "rules": {"groups": [{"conditions": [
        {"source": "file", "field": "favorite", "operator": "is", "value": "true"}]}]}})
    assert r.status_code == 200, r.text
    assert [t["id"] for t in scanned.get(f"/api/smart-lists/{r.json()['id']}/tomes").json()] == [tome_ids[0]]

    scanned.put(f"/api/favorites/series/{tome['series_id']}")
    r2 = scanned.post("/api/smart-lists", json={"name": "Séries favorites", "rules": {"groups": [{"conditions": [
        {"source": "series", "field": "favorite", "operator": "is", "value": "true"}]}]}})
    got = scanned.get(f"/api/smart-lists/{r2.json()['id']}/tomes").json()
    assert got and all(t["series_id"] == tome["series_id"] for t in got)

    scanned.delete(f"/api/favorites/tomes/{tome_ids[0]}")
    scanned.delete(f"/api/favorites/series/{tome['series_id']}")
    scanned.delete(f"/api/smart-lists/{r.json()['id']}")
    scanned.delete(f"/api/smart-lists/{r2.json()['id']}")


def test_diagnostic_orphelins_favoris(scanned):
    admin_id = _count("select id from users where username = 'admin'")
    con = sqlite3.connect(os.environ["DB_PATH"])
    con.execute("insert into user_favorites (user_id, tome_id, sort_order, created_at) values (?, 77777, 0, '2026-01-01')", (admin_id,))
    con.commit()
    con.close()
    keys = {i["orphan_key"] for i in scanned.get("/api/health-check").json()["issues"] if i["type"] == "orphaned_data"}
    assert "user_favorites_tome" in keys
    assert scanned.delete("/api/health-check/orphaned-data/user_favorites_tome").json() == {"deleted": 1}
