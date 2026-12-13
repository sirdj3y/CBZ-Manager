"""Fiches auteur depuis Wikipédia / Wikidata / Commons (issue #32), Wikimédia simulé."""
import io
import json

import httpx
import pytest
from PIL import Image

from backend.services import author_profiles as svc
from backend.services import http_client

NAME = "Akira Toriyama"


def _jpeg():
    out = io.BytesIO()
    Image.new("RGB", (900, 1200), (200, 100, 50)).save(out, "JPEG")
    return out.getvalue()


SUMMARY = {
    "type": "standard", "title": "Akira Toriyama",
    "description": "auteur de manga et character designer japonais (1955-2024)",
    "extract": "Akira Toriyama est un auteur de manga japonais né le 5 avril 1955.",
    "wikibase_item": "Q208582",
    "originalimage": {"source": "https://upload.wikimedia.org/wikipedia/commons/e/ec/Akira_Toriyama_mangaka.jpg"},
    "content_urls": {"desktop": {"page": "https://fr.wikipedia.org/wiki/Akira_Toriyama"}},
}
ENTITY = {"entities": {"Q208582": {"claims": {
    "P569": [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"time": "+1955-04-05T00:00:00Z", "precision": 11}}}}],
    "P570": [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"time": "+2024-03-01T00:00:00Z", "precision": 11}}}}],
    "P21": [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"id": "Q6581097"}}}}],
    "P19": [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"id": "Q1"}}}}],
    "P27": [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"id": "Q17"}}}}],
    "P1559": [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"text": "鳥山 明", "language": "ja"}}}}],
}}}}
LABELS = {"entities": {"Q1": {"labels": {"fr": {"value": "Kiyosu"}}}, "Q17": {"labels": {"fr": {"value": "Japon"}}}}}
COMMONS = {"query": {"pages": {"1": {"imageinfo": [{
    "thumburl": "https://upload.wikimedia.org/thumb.jpg",
    "descriptionurl": "https://commons.wikimedia.org/wiki/File:Akira_Toriyama_mangaka.jpg",
    "extmetadata": {"Artist": {"value": "<a href='x'>Photographe</a>"}, "LicenseShortName": {"value": "CC BY-SA 4.0"}},
}]}}}}


class FakeWikimedia:
    def __init__(self):
        self.calls = []
        self.down = False

    def __call__(self, req: httpx.Request):
        url = str(req.url)
        self.calls.append(url)
        if self.down:
            return httpx.Response(503)
        if "list=search" in url:
            return httpx.Response(200, json={"query": {"search": [{"title": "Akira (manga)"}, {"title": "Akira Toriyama"}]}})
        if "/page/summary/Akira_Toriyama" in url:
            return httpx.Response(200, json=SUMMARY)
        if "/page/summary/" in url:
            return httpx.Response(404)
        if "Special:EntityData/Q208582" in url:
            return httpx.Response(200, json=ENTITY)
        if "wbgetentities" in url:
            return httpx.Response(200, json=LABELS)
        if "commons.wikimedia.org/w/api.php" in url:
            return httpx.Response(200, json=COMMONS)
        if url.startswith("https://upload.wikimedia.org/thumb.jpg"):
            return httpx.Response(200, content=_jpeg())
        return httpx.Response(404)


@pytest.fixture
def wiki(monkeypatch):
    fake = FakeWikimedia()
    monkeypatch.setattr(http_client.WIKIMEDIA, "transport", httpx.MockTransport(fake))
    monkeypatch.setattr(http_client.WIKIMEDIA, "min_interval", 0)
    monkeypatch.setattr(http_client.WIKIMEDIA, "backoff", 0.01)
    return fake


def _credit(client, name, tome_index=0):
    tome = [t for t in client.get("/api/tomes").json() if t["file_format"] == "cbz"][tome_index]
    assert client.put(f"/api/tomes/{tome['id']}/metadata", json={"Writer": name}).status_code == 200
    return tome


def test_regles_de_rapprochement():
    assert svc.title_matches("Toriyama Akira", "Akira Toriyama")
    assert svc.title_matches("Morris", "Morris (dessinateur)")
    assert not svc.title_matches("Akira Toriyama", "Akira (manga)")
    assert svc.title_match("Hermann", "Hermann (auteur)") == "exact"
    assert svc.title_match("Morris", "William Morris") == "partial"
    # Titre plus long que le nom : « illustrateur » ne suffit pas (William Morris, designer).
    assert not svc.looks_like_comics({"description": "illustrateur et designer britannique"}, strict=True)
    assert svc.looks_like_comics({"description": "auteur de bande dessinée belge"}, strict=True)
    assert svc.looks_like_comics({"description": "dessinateur belge de bande dessinée"})
    assert not svc.looks_like_comics({"description": "footballeur français"})
    assert svc.parse_wikipedia_url("https://fr.m.wikipedia.org/wiki/Akira_Toriyama") == ("fr.wikipedia.org", "Akira_Toriyama")
    with pytest.raises(ValueError):
        svc.parse_wikipedia_url("https://example.com/wiki/X")
    assert svc._wd_date({"time": "+1955-04-05T00:00:00Z", "precision": 11}) == "1955-04-05"
    assert svc._wd_date({"time": "+1955-00-00T00:00:00Z", "precision": 9}) == "1955"
    assert svc._commons_filename("https://upload.wikimedia.org/wikipedia/commons/thumb/e/ec/A_b.jpg/320px-A_b.jpg") == "A_b.jpg"
    assert svc._commons_filename("https://upload.wikimedia.org/wikipedia/fr/e/ec/Logo.png") is None


def test_fiche_trouvee_puis_en_cache(scanned, wiki):
    _credit(scanned, NAME)
    r = scanned.get("/api/authors/profile", params={"name": "akira toriyama"})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["status"] == "found" and p["source"] == "wikipedia"
    assert p["birth_date"] == "1955-04-05" and p["death_date"] == "2024-03-01"
    assert p["birth_place"] == "Kiyosu" and p["country"] == "Japon" and p["native_name"] == "鳥山 明"
    assert p["gender"] == "m"
    assert p["photo_credit"] == "Photographe, CC BY-SA 4.0 · Wikimedia Commons"
    assert p["bio"].startswith("Akira Toriyama")
    photo = scanned.get(p["photo_url"])
    assert photo.status_code == 200 and photo.headers["content-type"] == "image/jpeg"
    assert max(Image.open(io.BytesIO(photo.content)).size) <= svc.PHOTO_MAX
    # Article d'homonyme non retenu, sans même être téléchargé.
    assert not any("Akira_(manga)" in c for c in wiki.calls)

    n = len(wiki.calls)
    assert scanned.get("/api/authors/profile", params={"name": NAME}).json()["status"] == "found"
    assert len(wiki.calls) == n  # gardée en base


def test_photo_refusee_fiche_gardee(scanned, wiki, monkeypatch):
    real = wiki.__call__

    def handler(req):
        if str(req.url).startswith("https://upload.wikimedia.org/"):
            return httpx.Response(429)
        return real(req)

    monkeypatch.setattr(http_client.WIKIMEDIA, "transport", httpx.MockTransport(handler))
    _credit(scanned, "Akira Toriyama", 0)
    r = scanned.post("/api/authors/profile/refresh", json={"name": "Akira Toriyama"})
    assert r.json()["status"] == "found" and r.json()["photo_url"] is None and r.json()["bio"]
    assert r.json()["photo_link"] == "https://upload.wikimedia.org/thumb.jpg"  # « Actualiser » réessaiera


def test_auteur_inconnu(scanned, wiki):
    assert scanned.get("/api/authors/profile", params={"name": "Personne Inconnue"}).status_code == 404
    assert wiki.calls == []


def test_panne_rien_enregistre(scanned, wiki):
    _credit(scanned, "Jean Panne", 1)
    wiki.down = True
    assert scanned.get("/api/authors/profile", params={"name": "Jean Panne"}).json()["status"] == "unavailable"
    wiki.down = False
    wiki.calls.clear()
    scanned.get("/api/authors/profile", params={"name": "Jean Panne"})
    assert wiki.calls  # la visite suivante réessaie
    wiki.down = True
    assert scanned.post("/api/authors/profile/refresh", json={"name": "Jean Panne"}).status_code == 503


@pytest.fixture
def images(monkeypatch):
    calls = []

    def handler(req):
        calls.append(str(req.url))
        if str(req.url) == "https://images.example.com/photo.jpg":
            return httpx.Response(200, content=_jpeg())
        if str(req.url) == "https://images.example.com/page.html":
            return httpx.Response(200, content=b"<html></html>")
        return httpx.Response(503)

    monkeypatch.setattr(http_client.IMAGES, "transport", httpx.MockTransport(handler))
    monkeypatch.setattr(http_client.IMAGES, "min_interval", 0)
    monkeypatch.setattr(http_client.IMAGES, "backoff", 0.01)
    return calls


def test_editer_la_fiche(scanned, wiki, images):
    _credit(scanned, "Toriyama", 2)
    # Import Wikipédia : pré-remplit le formulaire sans rien enregistrer ni télécharger la photo.
    r = scanned.post("/api/authors/profile/preview", json={"name": "Toriyama", "url": "https://fr.wikipedia.org/wiki/Akira_Toriyama"})
    assert r.status_code == 200, r.text
    pre = r.json()
    assert pre["birth_date"] == "1955-04-05" and pre["photo_link"] == "https://upload.wikimedia.org/thumb.jpg"
    assert not any(c.startswith("https://upload.wikimedia.org/thumb.jpg") for c in wiki.calls)
    assert scanned.post("/api/authors/profile/preview", json={"name": "Toriyama", "url": "https://example.com/x"}).status_code == 400

    base = {"name": "Toriyama", "bio": "Bio écrite à la main.", "birth_date": "1955-04-05", "country": "Japon",
            "wikipedia_url": "https://fr.wikipedia.org/wiki/Akira_Toriyama",
            "bedetheque_url": "https://www.bedetheque.com/auteur-5837-BD-Toriyama-Akira.html",
            "photo_link": "https://images.example.com/photo.jpg"}
    assert scanned.put("/api/authors/profile", json={**base, "birth_date": "5 avril"}).status_code == 400
    assert scanned.put("/api/authors/profile", json={**base, "bedetheque_url": "https://example.com/a"}).status_code == 400
    assert scanned.put("/api/authors/profile", json={**base, "photo_link": "https://images.example.com/page.html"}).status_code == 400
    # Site de l'image muet : 503, rien d'enregistré.
    assert scanned.put("/api/authors/profile", json={**base, "photo_link": "https://images.example.com/down.jpg"}).status_code == 503
    assert not any(x["name_key"] == "toriyama" for x in scanned.get("/api/authors/photos").json())

    r = scanned.put("/api/authors/profile", json=base)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["status"] == "found" and p["locked"] and p["bio"] == "Bio écrite à la main."
    assert p["wikipedia_url"] == base["wikipedia_url"] and p["source"] == "bedetheque" and p["bedetheque_url"] == base["bedetheque_url"]
    assert scanned.get(p["photo_url"]).status_code == 200
    photos = scanned.get("/api/authors/photos").json()
    assert {"name_key": "toriyama", "photo_url": p["photo_url"]} in photos

    # Même lien : la photo n'est pas retéléchargée.
    n = len(images)
    assert scanned.put("/api/authors/profile", json={**base, "bio": "Autre"}).json()["photo_url"] == p["photo_url"]
    assert len(images) == n

    # Tout vidé = « aucune fiche » ; « Actualiser » ne cherche plus rien.
    r = scanned.put("/api/authors/profile", json={"name": "Toriyama"})
    assert r.json()["status"] == "not_found" and r.json()["photo_url"] is None
    assert not any(x["name_key"] == "toriyama" for x in scanned.get("/api/authors/photos").json())
    wiki.calls.clear()
    assert scanned.post("/api/authors/profile/refresh", json={"name": "Toriyama"}).json()["status"] == "not_found"
    assert wiki.calls == []


def test_fusion_transfere_la_fiche(scanned, wiki):
    _credit(scanned, "A. Toriyama", 3)
    assert scanned.put("/api/authors/profile", json={"name": "A. Toriyama", "bio": "x"}).status_code == 200
    r = scanned.post("/api/library/authors/merge", json={"kind": "author", "sources": ["A. Toriyama"], "target": "Akira T."})
    assert r.status_code == 200, r.text
    wiki.calls.clear()
    assert scanned.get("/api/authors/profile", params={"name": "Akira T."}).json()["status"] == "found"
    assert wiki.calls == []


def test_recuperation_en_tache_de_fond(scanned, wiki, monkeypatch):
    """Fiches manquantes récupérées d'un coup (démarrage, scan, nouvel auteur — issue #35)."""
    import asyncio

    from backend.services import author_sync

    _credit(scanned, "Akira Toriyama, Auteur Sansfiche", 1)
    # Seuls les auteurs sans fiche sont cherchés.
    names = asyncio.run(_missing())
    assert "Auteur Sansfiche" in names
    stats = asyncio.run(author_sync.fetch_missing())
    assert stats["stopped"] is False and stats["found"] + stats["not_found"] >= 1
    assert asyncio.run(_missing()) == []
    p = scanned.get("/api/authors/profile", params={"name": "Auteur Sansfiche"}).json()
    assert p["status"] == "not_found"
    logs = scanned.get("/api/logs").json()
    assert any(l["action"] == "author_profiles" for l in (logs.get("items", logs) if isinstance(logs, dict) else logs))

    # Wikimédia en panne : arrêt, rien d'enregistré, reprise au prochain passage.
    _credit(scanned, "Autre Nouveau", 1)
    wiki.down = True
    stats = asyncio.run(author_sync.fetch_missing())
    assert stats["stopped"] is True
    assert asyncio.run(_missing()) == ["Autre Nouveau"]

    # Désactivée dans les tests : request() ne programme rien.
    author_sync.request(0)
    assert author_sync._timer is None


async def _missing():
    from backend.database import AsyncSessionLocal
    from backend.services import author_sync
    async with AsyncSessionLocal() as db:
        return await author_sync.missing_authors(db)


def test_liste_des_auteurs_roles_et_comptes(scanned):
    """Grille des auteurs (issue #37) : rôle affiché, album compté une fois même si l'auteur
    en signe scénario et dessin."""
    tome = [t for t in scanned.get("/api/tomes").json() if t["file_format"] == "cbz"][0]
    assert scanned.put(f"/api/tomes/{tome['id']}/metadata", json={"Writer": "Solo Complet", "Penciller": "Solo Complet"}).status_code == 200
    a = next(x for x in scanned.get("/api/library/authors").json()["authors"] if x["name"] == "Solo Complet")
    assert a["tomes"] == 1 and a["roles"] == ["penciller", "writer"]


BDT_PAGE = """<html><body>
<div class="bdt-auh-photo"><a href="#"><img src="https://www.bedetheque.com/media/Photos/Photo_1.jpg"></a></div>
<div class="bdt-auh-facts"><dl>
<dt>Naissance</dt><dd>le 05/04/1955 · <span class="bdt-country">ÉTATS-UNIS</span></dd>
<dt>Décès</dt><dd>le 01/03/2024</dd><dt>Activité</dt><dd>1980 – 2027</dd>
</dl></div>
<section class="bdt-auteur-bio"><div class="bdt-bio"><p>Premier paragraphe.</p><p>Second   paragraphe.</p><p>Texte © Éditeur</p></div></section>
</body></html>"""


def test_import_bedetheque(scanned, monkeypatch):
    """« Importer » depuis la page auteur Bedetheque (issue #41)."""
    calls = []

    def handler(req):
        calls.append(str(req.url))
        if "/auteur-1-BD-Test.html" in str(req.url):
            return httpx.Response(200, text=BDT_PAGE)
        if str(req.url).endswith("/Photo_1.jpg"):
            return httpx.Response(200, content=_jpeg())
        if "/auteur-2-BD-Bloque.html" in str(req.url):
            return httpx.Response(403, headers={"cf-mitigated": "challenge"})
        return httpx.Response(404)

    monkeypatch.setattr(http_client.BEDETHEQUE, "transport", httpx.MockTransport(handler))
    monkeypatch.setattr(http_client.BEDETHEQUE, "min_interval", 0)
    _credit(scanned, "Auteur Bdt", 1)
    url = "https://www.bedetheque.com/auteur-1-BD-Test.html"
    r = scanned.post("/api/authors/profile/preview", json={"name": "Auteur Bdt", "url": url})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["birth_date"] == "1955-04-05" and d["death_date"] == "2024-03-01" and d["country"] == "États-Unis"
    assert d["bio"] == "Premier paragraphe.\n\nSecond paragraphe." and d["bedetheque_url"] == url
    assert d["photo_link"] == "https://www.bedetheque.com/media/Photos/Photo_1.jpg"
    # Enregistrement : photo téléchargée via le client Bedetheque.
    p = scanned.put("/api/authors/profile", json={"name": "Auteur Bdt", **{k: d[k] for k in ("bio", "birth_date", "death_date", "country", "photo_link", "bedetheque_url")}}).json()
    assert p["photo_url"] and any(c.endswith("/Photo_1.jpg") for c in calls)
    # Protection anti-robots : message clair, rien de contourné ni d'enregistré.
    r = scanned.post("/api/authors/profile/preview", json={"name": "Auteur Bdt", "url": "https://www.bedetheque.com/auteur-2-BD-Bloque.html"})
    assert r.status_code == 503 and "anti-robots" in r.json()["detail"]
    # Photo absente sur le site : erreur claire à l'enregistrement.
    r = scanned.put("/api/authors/profile", json={"name": "Auteur Bdt", "photo_link": "https://www.bedetheque.com/media/Photos/Photo_9.jpg"})
    assert r.status_code == 400
