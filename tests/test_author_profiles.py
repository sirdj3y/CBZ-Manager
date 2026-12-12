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
    r = scanned.put("/api/authors/profile/source", json={"name": "Akira Toriyama", "url": "https://fr.wikipedia.org/wiki/Akira_Toriyama"})
    assert r.json()["status"] == "found" and r.json()["photo_url"] is None and r.json()["bio"]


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


def test_corriger_la_source(scanned, wiki):
    _credit(scanned, "Toriyama", 2)
    r = scanned.put("/api/authors/profile/source", json={"name": "Toriyama", "url": "https://example.com/x"})
    assert r.status_code == 400
    r = scanned.put("/api/authors/profile/source", json={"name": "Toriyama", "url": "https://fr.wikipedia.org/wiki/Akira_Toriyama"})
    assert r.json()["status"] == "found" and r.json()["locked"] is True
    r = scanned.put("/api/authors/profile/source", json={"name": "Toriyama", "url": ""})
    assert r.json()["status"] == "not_found" and r.json()["photo_url"] is None
    wiki.calls.clear()
    assert scanned.post("/api/authors/profile/refresh", json={"name": "Toriyama"}).json()["status"] == "not_found"
    assert wiki.calls == []  # « aucune fiche » choisi à la main : jamais remplacé


def test_fusion_transfere_la_fiche(scanned, wiki):
    _credit(scanned, "A. Toriyama", 3)
    assert scanned.put("/api/authors/profile/source", json={"name": "A. Toriyama", "url": "https://fr.wikipedia.org/wiki/Akira_Toriyama"}).status_code == 200
    r = scanned.post("/api/library/authors/merge", json={"kind": "author", "sources": ["A. Toriyama"], "target": "Akira T."})
    assert r.status_code == 200, r.text
    wiki.calls.clear()
    assert scanned.get("/api/authors/profile", params={"name": "Akira T."}).json()["status"] == "found"
    assert wiki.calls == []
