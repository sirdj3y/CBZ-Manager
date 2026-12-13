"""Page éditeur (issue #36) — fiche préparée en base : le serveur de test n'appelle jamais
Wikipédia (AUTHOR_ONLINE_LOOKUP=false)."""
import io
import os
import sqlite3
from pathlib import Path

from PIL import Image

from helpers import goto

EDITEUR = "Éditions Testeuses"


def _set_publisher(page, tome_id, name):
    r = page.request.put(f"/api/tomes/{tome_id}/metadata", data={"Publisher": name})
    assert r.ok, r.text()


def test_page_editeur(page):
    page.set_viewport_size({"width": 1280, "height": 900})
    goto(page, "/")
    tome = [t for t in page.request.get("/api/tomes").json() if t["file_format"] == "cbz"][0]
    data = Path(os.environ["CBZ_E2E_DATA"])
    con = sqlite3.connect(data / "db.sqlite")
    cur = con.execute(
        "insert into publisher_profiles (name_key, name, status, source, source_url, description, bio, website, founded, "
        "country, logo_link, logo_version, locked) values ('editions testeuses', ?, 'found', 'wikipedia', "
        "'https://fr.wikipedia.org/wiki/Editions_Testeuses', 'maison d''édition belge', ?, 'https://www.testeuses.example', "
        "'1922', 'Belgique', 'https://upload.wikimedia.org/logo.png', 1, 0)",
        (EDITEUR, "Les Éditions Testeuses publient des bandes dessinées. " * 12))
    pid = cur.lastrowid
    con.commit()
    con.close()
    logo = data / "publisher_logos" / f"{pid}.png"
    logo.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    Image.new("RGBA", (400, 160), (200, 40, 40, 255)).save(buf, "PNG")
    logo.write_bytes(buf.getvalue())
    try:
        _set_publisher(page, tome["id"], EDITEUR)

        # Depuis la fiche album : le nom de l'éditeur mène à sa page.
        goto(page, f"/tomes/{tome['id']}")
        page.locator(".tome-credit-value", has_text=EDITEUR).click()
        page.wait_for_url("**/publishers/*")
        page.locator("[data-testid=publisher-logo]").wait_for()
        assert "Maison d'édition belge" in page.locator("[data-testid=publisher-head]").inner_text()
        cards = page.locator("[data-testid=publisher-cards]").inner_text()
        for txt in ("1922", "Belgique", "testeuses.example ↗", "Wikipédia ↗"):
            assert txt in cards, (txt, cards)
        assert page.locator("[data-testid=publisher-series]").count() == 1
        assert page.locator("[data-testid=profile-album]").count() == 1
        page.locator(".pub-main").screenshot(path="e2e/artifacts/page-editeur.png")
        # Toute la largeur disponible, comme une page série (issue #40).
        w = page.evaluate("document.querySelector('.pub-main').getBoundingClientRect().width")
        side = page.evaluate("document.querySelector('.sidebar').getBoundingClientRect().width")
        page.set_viewport_size({"width": 1900, "height": 900})
        w2 = page.evaluate("document.querySelector('.pub-main').getBoundingClientRect().width")
        assert w2 >= 1900 - side - 40 and w2 > w, (w, w2, side)
        page.set_viewport_size({"width": 1280, "height": 900})
        # Fil d'Ariane : retour sur l'onglet Éditeurs (issue #39).
        nav = page.locator("[data-testid=publisher-nav]")
        assert nav.locator(".breadcrumb-chevron").first.is_disabled() and nav.locator(".breadcrumb-chevron").nth(1).is_disabled()
        nav.get_by_role("button", name="Éditeurs").click()
        page.wait_for_url("**/authors?tab=publishers")
        page.locator(".authors-tab.active", has_text="Éditeurs").wait_for()

        # Logo sur la page Auteurs (onglet Éditeurs) et dans la recherche.
        goto(page, "/authors")
        page.get_by_role("button", name="Éditeurs").click()
        page.locator("[data-testid=person-card]", has_text=EDITEUR).locator("[data-testid=publisher-card-logo]").wait_for()
        page.keyboard.press("Control+k")
        page.keyboard.type("testeuses")
        page.locator("[data-testid=search-publisher-logo]").first.wait_for()
        page.keyboard.press("Enter")
        page.wait_for_url("**/publishers/*")

        # Éditer : site web sans « https:// », logo retiré.
        page.get_by_role("button", name="Éditer").click()
        box = page.locator("[data-testid=publisher-edit]")
        box.wait_for()
        assert box.locator("#pe-founded").input_value() == "1922"
        box.locator("#pe-website").fill("nouveau-site.example")
        box.locator("#pe-logo").fill("")
        box.get_by_role("button", name="Enregistrer").click()
        page.get_by_text("nouveau-site.example ↗").wait_for()
        assert page.locator("[data-testid=publisher-logo]").count() == 0
    finally:
        _set_publisher(page, tome["id"], "")
        con = sqlite3.connect(data / "db.sqlite")
        con.execute("delete from publisher_profiles where name_key = 'editions testeuses'")
        con.commit()
        con.close()


def test_credits_album_alignes(page):
    """Fiche album : dessinateur, scénariste et éditeur alignés sur la même ligne."""
    page.set_viewport_size({"width": 1280, "height": 900})
    goto(page, "/")
    tome = [t for t in page.request.get("/api/tomes").json() if t["file_format"] == "cbz"][0]
    old = page.request.get(f"/api/tomes/{tome['id']}/metadata").json()
    r = page.request.put(f"/api/tomes/{tome['id']}/metadata", data={"Writer": "Marion Montaigne", "Penciller": "Marion Montaigne", "Publisher": "Charivari"})
    assert r.ok, r.text()
    try:
        goto(page, f"/tomes/{tome['id']}")
        values = page.locator(".tome-credits .tome-credit-value")
        values.first.wait_for()
        tops = [round(values.nth(i).bounding_box()["y"]) for i in range(values.count())]
        assert len(tops) == 3 and max(tops) - min(tops) <= 1, tops
        page.locator(".tome-credits").screenshot(path="e2e/artifacts/album-credits.png")
    finally:
        page.request.put(f"/api/tomes/{tome['id']}/metadata", data={k: old.get(k) or "" for k in ("Writer", "Penciller", "Publisher")})
