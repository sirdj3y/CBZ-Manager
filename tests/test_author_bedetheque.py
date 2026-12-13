"""Fiches auteur : Bedetheque en source prioritaire (issue #33).

Les liens vers les pages auteur sont relevés sur les fiches album et série déjà lues, puis la
page auteur est lue en tâche de fond et complétée par Wikipédia. Bedetheque et Wikimédia
sont simulés ; tests/fixtures/bedetheque/auteur.html est une vraie page (Julien Neel)."""
import asyncio
from pathlib import Path

import httpx
import pytest

from backend.services import author_sync, http_client
from backend.services import scraper_bedetheque as bd
from backend.services import author_profiles as svc
from tests.test_author_profiles import BDT_PAGE, _credit, _jpeg, wiki  # noqa: F401 (fixture)

FIX = Path(__file__).parent / "fixtures" / "bedetheque"
NEEL = "https://www.bedetheque.com/auteur-9112-BD-Neel-Julien.html"
TORIYAMA = "https://www.bedetheque.com/auteur-5837-BD-Toriyama-Akira.html"


class FakeBedetheque:
    def __init__(self):
        self.calls = []
        self.blocked = False

    def __call__(self, req: httpx.Request):
        url = str(req.url)
        self.calls.append(url)
        if self.blocked:
            return httpx.Response(403, headers={"cf-mitigated": "challenge"})
        if url == NEEL:
            return httpx.Response(200, text=(FIX / "auteur.html").read_text())
        if url == TORIYAMA or "/auteur-7" in url:
            return httpx.Response(200, text=BDT_PAGE)
        if "/auteur-80-" in url:  # page sans photo, dates ni biographie
            return httpx.Response(200, text='<div class="bdt-auh-photo"><span class="bdt-img is-absente"></span></div>')
        if "/serie-90-BD-Lou__10000.html" in url:
            return httpx.Response(200, text=(FIX / "serie.html").read_text())
        if url.endswith(".jpg"):
            return httpx.Response(200, content=_jpeg())
        return httpx.Response(404)


@pytest.fixture
def bdt(monkeypatch):
    fake = FakeBedetheque()
    monkeypatch.setattr(http_client.BEDETHEQUE, "transport", httpx.MockTransport(fake))
    monkeypatch.setattr(http_client.BEDETHEQUE, "min_interval", 0)
    monkeypatch.setattr(http_client.BEDETHEQUE, "backoff", 0.01)
    bd.take_pending_links()
    return fake


def test_liens_auteur_releves_sur_les_fiches():
    album = bd.author_links((FIX / "album.html").read_text())
    assert album == {"Julien Neel": NEEL}
    serie = bd.author_links((FIX / "serie.html").read_text())
    assert serie["Carole Neel"] == "https://www.bedetheque.com/auteur-12986-BD-Neel-Carole.html"
    assert not any(n.startswith("<") for n in serie)  # « <Collectif> » ignoré


def test_bibliographie():
    biblio = svc.parse_bedetheque_bibliography((FIX / "auteur.html").read_text())
    names = [b["name"] for b in biblio]
    assert names[0] == "50 ans d'édition Glénat" and "L'Atelier Mastodonte" in names
    assert "Lou !" in names
    mastodonte = next(b for b in biblio if b["name"] == "L'Atelier Mastodonte")
    assert mastodonte["url"] == "https://www.bedetheque.com/serie-38875-BD-Atelier-Mastodonte.html"
    assert (mastodonte["from"], mastodonte["to"]) == ("2013", "2019")
    assert all(b["url"].startswith("https://www.bedetheque.com/serie-") for b in biblio)


def _remember(*pairs):
    html = "".join(f'<a href="{u}" title="Voir la fiche">{n}</a>' for n, u in pairs)
    bd.remember_author_links(html)


@pytest.fixture
def sans_toriyama():
    """La fiche et le lien de Toriyama sont partagés avec tests/test_author_profiles.py
    (même base) : remis à zéro après le test."""
    yield
    asyncio.run(_forget("akira toriyama"))


async def _forget(key):
    from sqlalchemy import delete

    from backend.database import AsyncSessionLocal
    from backend.models.db_models import AuthorProfile, BedethequeAuthorLink
    async with AsyncSessionLocal() as db:
        await db.execute(delete(AuthorProfile).where(AuthorProfile.name_key == key))
        await db.execute(delete(BedethequeAuthorLink).where(BedethequeAuthorLink.name_key == key))
        await db.commit()


def test_bedetheque_prioritaire_wikipedia_en_complement(scanned, wiki, bdt, sans_toriyama):
    # Fiche Wikipédia déjà en base (lieu de naissance, nom d'origine, photo Commons).
    _credit(scanned, "Akira Toriyama, Julien Neel", 1)
    p = scanned.get("/api/authors/profile", params={"name": "Akira Toriyama"}).json()
    assert p["source"] == "wikipedia" and p["birth_place"] == "Kiyosu"

    # Lien relevé sur une fiche album (« Toriyama, Akira » sur Bedetheque).
    _remember(("Toriyama, Akira", TORIYAMA), ("Neel, Julien", NEEL), ("Hors, Bibliotheque", "https://www.bedetheque.com/auteur-1-BD-X.html"))
    wiki_calls = len(wiki.calls)
    stats = asyncio.run(author_sync.fetch_missing())
    assert stats["bedetheque"] == {"found": 2, "stopped": False}
    # Auteur absent de la bibliothèque : lien gardé, page jamais lue.
    assert not any("auteur-1-BD-X" in c for c in bdt.calls)

    p = scanned.get("/api/authors/profile", params={"name": "Akira Toriyama"}).json()
    assert p["source"] == "bedetheque" and p["bedetheque_url"] == TORIYAMA
    assert p["bio"] == "Premier paragraphe.\n\nSecond paragraphe."  # Bedetheque d'abord
    assert p["country"] == "États-Unis" and p["birth_date"] == "1955-04-05"
    assert p["birth_place"] == "Kiyosu" and p["native_name"] == "鳥山 明"  # complément Wikipédia
    assert p["wikipedia_url"] == "https://fr.wikipedia.org/wiki/Akira_Toriyama"
    assert p["photo_link"] == "https://www.bedetheque.com/media/Photos/Photo_1.jpg" and p["photo_url"]
    # La fiche Wikipédia déjà connue n'est pas relue pour Toriyama.
    assert not any("Akira_Toriyama" in c for c in wiki.calls[wiki_calls:])

    neel = scanned.get("/api/authors/profile", params={"name": "Julien Neel"}).json()
    assert neel["status"] == "found" and neel["birth_date"] == "1976-04-26" and neel["country"] == "France"
    assert neel["wikipedia_url"] is None and len(neel["bibliography"]) > 5

    # Une seule lecture : le passage suivant ne relit rien.
    n = len(bdt.calls)
    assert asyncio.run(author_sync.fetch_missing())["bedetheque"]["found"] == 0
    assert len(bdt.calls) == n

    # « Actualiser » relit Bedetheque puis Wikipédia.
    r = scanned.post("/api/authors/profile/refresh", json={"name": "Akira Toriyama"})
    assert r.status_code == 200 and r.json()["source"] == "bedetheque" and len(bdt.calls) > n


def test_bedetheque_bloque_ou_fiche_editee(scanned, wiki, bdt):
    edite, bloque = "https://www.bedetheque.com/auteur-71-BD-Edite.html", "https://www.bedetheque.com/auteur-72-BD-Bloque.html"
    _credit(scanned, "Auteur Edite, Auteur Bloque", 2)
    # Fiche éditée à la main : jamais remplacée.
    assert scanned.put("/api/authors/profile", json={"name": "Auteur Edite", "bio": "À la main."}).status_code == 200
    _remember(("Edite, Auteur", edite), ("Bloque, Auteur", bloque))
    # Protection anti-robots : arrêt sans rien marquer, reprise au passage suivant.
    bdt.blocked = True
    stats = asyncio.run(author_sync.fetch_missing())
    assert stats["bedetheque"]["stopped"] is True
    assert scanned.get("/api/authors/profile", params={"name": "Auteur Bloque"}).json()["source"] != "bedetheque"
    bdt.blocked = False
    assert asyncio.run(author_sync.fetch_missing())["bedetheque"]["found"] == 1
    assert scanned.get("/api/authors/profile", params={"name": "Auteur Bloque"}).json()["source"] == "bedetheque"
    p = scanned.get("/api/authors/profile", params={"name": "Auteur Edite"}).json()
    assert p["bio"] == "À la main." and p["bedetheque_url"] == edite  # lien proposé pour l'édition
    assert not any("auteur-71" in c for c in bdt.calls)


def test_liens_releves_a_la_lecture_d_une_serie(bdt, monkeypatch):
    """Toute page album/série lue via scraper_bedetheque mémorise ses liens auteur."""
    monkeypatch.setattr(http_client.BEDETHEQUE, "transport", httpx.MockTransport(
        lambda req: httpx.Response(200, text=(FIX / "serie.html").read_text())))
    asyncio.run(bd.fetch_series_page_albums("https://www.bedetheque.com/serie-1-BD-X.html", "X"))
    assert ("Julien Neel", NEEL) in bd.take_pending_links()


def test_fusion_transfere_le_lien(scanned, bdt):
    url = "https://www.bedetheque.com/auteur-73-BD-Fusion.html"
    _credit(scanned, "J. Fusion", 3)
    _remember(("Fusion, J.", url))
    asyncio.run(_save_pending())
    r = scanned.post("/api/library/authors/merge", json={"kind": "author", "sources": ["J. Fusion"], "target": "Jean Fusion"})
    assert r.status_code == 200, r.text
    assert scanned.get("/api/authors/profile", params={"name": "Jean Fusion"}).json()["bedetheque_url"] == url


async def _save_pending():
    from backend.database import AsyncSessionLocal
    async with AsyncSessionLocal() as db:
        await author_sync.save_links(db, bd.take_pending_links())


def test_page_bedetheque_vide(scanned, wiki, bdt):
    _credit(scanned, "Auteur Vide", 2)
    _remember(("Vide, Auteur", "https://www.bedetheque.com/auteur-80-BD-Vide.html"))
    asyncio.run(author_sync.fetch_missing())
    p = scanned.get("/api/authors/profile", params={"name": "Auteur Vide"}).json()
    assert p["status"] == "not_found" and p["photo_url"] is None, (p, bdt.calls)


def test_mettre_a_jour_les_auteurs_lit_les_pages_serie(scanned, wiki, bdt):
    """Menu Scanner › « Mettre à jour les auteurs et éditeurs » (issue #44) : lit les pages
    série dont un auteur n'a pas encore de lien, puis les fiches."""
    tome = _credit(scanned, "Julien Neel", 3)
    asyncio.run(_forget("julien neel"))
    asyncio.run(_set_series_url(tome["series_id"], "https://www.bedetheque.com/serie-90-BD-Lou.html"))
    try:
        stats = asyncio.run(author_sync.fetch_missing(read_series=True))
        assert any("serie-90-BD-Lou__10000" in c for c in bdt.calls)
        assert stats["bedetheque"]["found"] >= 1
        p = scanned.get("/api/authors/profile", params={"name": "Julien Neel"}).json()
        assert p["source"] == "bedetheque" and p["birth_date"] == "1976-04-26"
        # Lien désormais connu : la page série n'est plus relue.
        n = sum("serie-90" in c for c in bdt.calls)
        asyncio.run(author_sync.fetch_missing(read_series=True))
        assert sum("serie-90" in c for c in bdt.calls) == n
        logs = scanned.get("/api/logs").json()
        items = logs.get("items", logs) if isinstance(logs, dict) else logs
        assert any("pages série lues" in (l.get("description") or "") for l in items)
        # État exposé au menu Scanner.
        r = scanned.get("/api/authors/sync")
        assert r.status_code == 200 and r.json()["status"] in ("idle", "done", "running")
    finally:
        asyncio.run(_set_series_url(tome["series_id"], None))


async def _set_series_url(series_id, url):
    from backend.database import AsyncSessionLocal
    from backend.models.db_models import Series
    async with AsyncSessionLocal() as db:
        s = await db.get(Series, series_id)
        s.bedetheque_url = url
        await db.commit()

