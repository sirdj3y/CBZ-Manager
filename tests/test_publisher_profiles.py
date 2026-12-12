"""Fiches éditeur (issue #36) : Wikipédia / Wikidata / Commons simulés."""
import asyncio
import io

import httpx
import pytest
from PIL import Image

from backend.services import http_client
from backend.services import publisher_profiles as svc


def _png():
    out = io.BytesIO()
    Image.new("RGBA", (800, 300), (200, 30, 30, 0)).save(out, "PNG")
    return out.getvalue()


SUMMARY = {
    "type": "standard", "title": "Éditions Dupuis",
    "description": "maison d'édition belge de bande dessinée",
    "extract": "Dupuis est une maison d'édition belge fondée en 1922.",
    "wikibase_item": "Q1",
    "content_urls": {"desktop": {"page": "https://fr.wikipedia.org/wiki/%C3%89ditions_Dupuis"}},
}
ENTITY = {"entities": {"Q1": {"claims": {
    "P856": [{"rank": "normal", "mainsnak": {"datavalue": {"value": "https://www.dupuis.com"}}}],
    "P571": [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"time": "+1922-00-00T00:00:00Z", "precision": 9}}}}],
    "P17": [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"id": "Q31"}}}}],
    "P154": [{"rank": "normal", "mainsnak": {"datavalue": {"value": "Dupuis logo.svg"}}}],
}}}}


class FakeWikimedia:
    def __init__(self):
        self.calls = []
        self.down = False

    def __call__(self, req):
        url = str(req.url)
        self.calls.append(url)
        if self.down:
            return httpx.Response(503)
        if "list=search" in url:
            return httpx.Response(200, json={"query": {"search": [
                {"title": "Dupuis (homonymie)"}, {"title": "Jean Dupuis"}, {"title": "Éditions Dupuis"}]}})
        if "/page/summary/" in url and "Dupuis" in url and "ditions" in url:
            return httpx.Response(200, json=SUMMARY)
        if "/page/summary/" in url:
            return httpx.Response(404)
        if "Special:EntityData/Q1" in url:
            return httpx.Response(200, json=ENTITY)
        if "wbgetentities" in url:
            return httpx.Response(200, json={"entities": {"Q31": {"labels": {"fr": {"value": "Belgique"}}}}})
        if "commons.wikimedia.org/w/api.php" in url:
            return httpx.Response(200, json={"query": {"pages": {"1": {"imageinfo": [{"thumburl": "https://upload.wikimedia.org/logo.png"}]}}}})
        if url.startswith("https://upload.wikimedia.org/logo.png"):
            return httpx.Response(200, content=_png())
        return httpx.Response(404)


@pytest.fixture
def wiki(monkeypatch):
    fake = FakeWikimedia()
    for client in (http_client.WIKIMEDIA, http_client.IMAGES):
        monkeypatch.setattr(client, "transport", httpx.MockTransport(fake))
        monkeypatch.setattr(client, "min_interval", 0)
        monkeypatch.setattr(client, "backoff", 0.01)
    return fake


def _publisher(client, name, tome_index=0):
    tome = [t for t in client.get("/api/tomes").json() if t["file_format"] == "cbz"][tome_index]
    assert client.put(f"/api/tomes/{tome['id']}/metadata", json={"Publisher": name}).status_code == 200
    return tome


def test_regles_de_rapprochement():
    assert svc.title_match("Dupuis", "Éditions Dupuis") == "partial"
    assert svc.title_match("Le Lombard", "Éditions du Lombard") == "partial"
    assert svc.title_match("Glénat", "Glénat (maison d'édition)") == "exact"
    assert svc.title_match("Dupuis", "Jean Dupuis") is None  # homonyme
    assert svc.title_match("Soleil", "Soleil (étoile)") == "exact"
    assert not svc.looks_like_publisher({"description": "étoile du Système solaire"})
    assert svc.looks_like_publisher({"description": "maison d'édition française"})
    assert svc.looks_like_publisher({"description": "magazine de bande dessinée humoristique"})


def test_fiche_trouvee(scanned, wiki):
    _publisher(scanned, "Dupuis", 0)
    r = scanned.get("/api/publishers/profile", params={"name": "dupuis"})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["status"] == "found" and p["website"] == "https://www.dupuis.com"
    assert p["founded"] == "1922" and p["country"] == "Belgique"
    logo = scanned.get(p["logo_url"])
    assert logo.status_code == 200 and logo.headers["content-type"] == "image/png"
    img = Image.open(io.BytesIO(logo.content))
    assert img.mode == "RGBA" and max(img.size) <= svc.LOGO_MAX  # transparence gardée
    assert {"name_key": "dupuis", "logo_url": p["logo_url"]} in scanned.get("/api/publishers/logos").json()
    assert not any("Jean_Dupuis" in c for c in wiki.calls)
    assert scanned.get("/api/publishers/profile", params={"name": "Inconnu SA"}).status_code == 404


def test_editer_la_fiche(scanned, wiki):
    _publisher(scanned, "Petit Éditeur", 1)
    base = {"name": "Petit Éditeur", "website": "petit-editeur.fr", "founded": "1990", "bio": "Créé à Lyon.",
            "logo_link": "https://upload.wikimedia.org/logo.png"}
    assert scanned.put("/api/publishers/profile", json={**base, "founded": "en 1990"}).status_code == 400
    r = scanned.put("/api/publishers/profile", json=base)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["locked"] and p["website"] == "https://petit-editeur.fr" and p["logo_url"]
    r = scanned.post("/api/publishers/profile/preview", json={"name": "Petit Éditeur", "url": "https://fr.wikipedia.org/wiki/%C3%89ditions_Dupuis"})
    assert r.status_code == 200 and r.json()["website"] == "https://www.dupuis.com" and "logo" not in r.json()
    r = scanned.put("/api/publishers/profile", json={"name": "Petit Éditeur"})
    assert r.json()["status"] == "not_found" and r.json()["logo_url"] is None
    wiki.calls.clear()
    assert scanned.post("/api/publishers/profile/refresh", json={"name": "Petit Éditeur"}).json()["status"] == "not_found"
    assert wiki.calls == []


def test_panne_et_tache_de_fond(scanned, wiki):
    from backend.database import AsyncSessionLocal
    from backend.services import author_sync

    async def missing():
        async with AsyncSessionLocal() as db:
            return await author_sync.missing_publishers(db)

    _publisher(scanned, "Éditeur Fond", 2)
    wiki.down = True
    assert scanned.get("/api/publishers/profile", params={"name": "Éditeur Fond"}).json()["status"] == "unavailable"
    stats = asyncio.run(author_sync.fetch_missing())
    assert stats["stopped"] and "Éditeur Fond" in asyncio.run(missing())
    wiki.down = False
    asyncio.run(author_sync.fetch_missing())
    assert "Éditeur Fond" not in asyncio.run(missing())


def test_fusion_transfere_la_fiche(scanned, wiki):
    _publisher(scanned, "Dupuis Éd.", 3)
    assert scanned.put("/api/publishers/profile", json={"name": "Dupuis Éd.", "bio": "x"}).status_code == 200
    r = scanned.post("/api/library/authors/merge", json={"kind": "publisher", "sources": ["Dupuis Éd."], "target": "Dupuis SA"})
    assert r.status_code == 200, r.text
    p = scanned.get("/api/publishers/profile", params={"name": "Dupuis SA"}).json()
    assert p["bio"] == "x"
