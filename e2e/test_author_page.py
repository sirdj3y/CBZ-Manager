"""Fiche auteur (issue #31) : construite depuis les métadonnées des albums."""
import json

from helpers import goto

AUTEUR = "Testeur Auteur"
AMI = "Dessin Ami"


def _set_credits(page, tome_id, writer, penciller):
    r = page.request.put(f"/api/tomes/{tome_id}/metadata", data={"Writer": writer, "Penciller": penciller})
    assert r.ok, r.text()


def test_fiche_auteur(page):
    page.set_viewport_size({"width": 1280, "height": 900})
    goto(page, "/")
    tomes = [t for t in page.request.get("/api/tomes").json() if t["file_format"] == "cbz"]
    first = tomes[0]
    second = next(t for t in tomes if t["series_id"] != first["series_id"])
    try:
        _set_credits(page, first["id"], AUTEUR, AMI)
        _set_credits(page, second["id"], AUTEUR, AUTEUR)

        # Depuis la page Auteurs : clic sur le nom → fiche.
        goto(page, "/authors")
        page.get_by_text(AUTEUR, exact=True).first.click()
        page.wait_for_url("**/authors/Testeur%20Auteur")
        head = page.locator("[data-testid=author-head]")
        head.wait_for()
        assert AUTEUR.upper() in head.inner_text().upper()
        assert "Scénariste et dessinateur" in head.inner_text()
        assert page.locator("[data-testid=author-series]").count() == 2
        # Albums listés sous les séries ; plus de « lu » ni d'années (issue #38).
        assert page.locator("[data-testid=profile-album]").count() == 2
        assert " lu" not in head.inner_text() and "Albums parus" not in head.inner_text()
        page.locator(".author-main").screenshot(path="e2e/artifacts/fiche-auteur.png")

        # Flèches précédent/suivant (issue #39), ordre alphabétique : Dessin Ami < Testeur Auteur.
        nav = page.locator("[data-testid=author-nav]")
        assert nav.locator(".breadcrumb-chevron").nth(1).is_disabled()
        nav.locator(".breadcrumb-chevron").first.click()
        page.wait_for_url("**/authors/Dessin%20Ami")
        nav.locator(".breadcrumb-chevron").nth(1).click()
        page.wait_for_url("**/authors/Testeur%20Auteur")
        assert AUTEUR.upper() in page.locator("[data-testid=author-head]").inner_text().upper()

        # Collaborateur → sa propre fiche.
        page.locator("[data-testid=author-collab]", has_text=AMI).click()
        page.wait_for_url("**/authors/Dessin%20Ami")
        assert "Dessinateur" in page.locator("[data-testid=author-head]").inner_text()

        # Un album de la liste → sa fiche.
        assert page.get_by_role("button", name="Voir ses albums").count() == 0
        page.locator("[data-testid=profile-album]").first.click()
        page.wait_for_url("**/tomes/*")

        # Fiche album : chaque nom crédité mène à sa fiche.
        goto(page, f"/tomes/{first['id']}")
        page.locator(".tome-credit-value", has_text=AMI).click()
        page.wait_for_url("**/authors/Dessin%20Ami")
    finally:
        _set_credits(page, first["id"], "", "")
        _set_credits(page, second["id"], "", "")


BDT = "https://www.bedetheque.com/auteur-5837-BD-Toriyama-Akira.html"
BIBLIO = [
    {"name": "Dragon Ball", "url": "https://www.bedetheque.com/serie-14988-BD-Dragon-Ball.html", "from": "1993", "to": "2019"},
    {"name": "Dr Slump", "url": "https://www.bedetheque.com/serie-1101-BD-Dr-Slump.html", "from": "1995", "to": None},
]


def test_fiche_auteur_en_ligne(page):
    """Photo, dates et biographie (issue #32) — fiche préparée en base : le serveur de test
    n'appelle jamais Wikipédia (AUTHOR_ONLINE_LOOKUP=false)."""
    import io
    import os
    import sqlite3
    from pathlib import Path

    from PIL import Image

    page.set_viewport_size({"width": 1280, "height": 900})
    goto(page, "/")
    tome = [t for t in page.request.get("/api/tomes").json() if t["file_format"] == "cbz"][0]
    data = Path(os.environ["CBZ_E2E_DATA"])
    bio = "Akira Toriyama est un auteur de manga japonais. " * 15
    con = sqlite3.connect(data / "db.sqlite")
    cur = con.execute(
        "insert into author_profiles (name_key, name, status, source, source_url, bio, birth_date, death_date, "
        "birth_place, country, native_name, gender, photo_version, photo_credit, photo_source_url, locked, "
        "wikipedia_url, bedetheque_url, bibliography) values "
        "('akira toriyama', 'Akira Toriyama', 'found', 'bedetheque', ?, ?, "
        "'1955-04-05', '2024-03-01', 'Kiyosu', 'Japon', '鳥山 明', 'm', 1, 'Photographe, CC BY-SA 4.0 · Wikimedia Commons', "
        "'https://commons.wikimedia.org/wiki/File:X.jpg', 0, 'https://fr.wikipedia.org/wiki/Akira_Toriyama', ?, ?)",
        (BDT, bio, BDT, json.dumps(BIBLIO)))
    pid = cur.lastrowid
    con.commit()
    con.close()
    photo = data / "author_photos" / f"{pid}.jpg"
    photo.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    Image.new("RGB", (300, 400), (180, 120, 60)).save(buf, "JPEG")
    photo.write_bytes(buf.getvalue())
    try:
        _set_credits(page, tome["id"], "Akira Toriyama", "Akira Toriyama")
        goto(page, "/authors/Akira%20Toriyama")
        page.locator("[data-testid=author-photo]").wait_for()
        assert "1955 – 2024" in page.locator("[data-testid=author-years]").inner_text()
        assert "鳥山 明" in page.locator(".author-name").inner_text()
        bio_box = page.locator("[data-testid=author-bio]")
        cards = page.locator("[data-testid=author-cards]").inner_text()
        for txt in ("5 avril 1955", "Kiyosu", "1er mars 2024", "à 68 ans", "Japon", "Wikipédia ↗", "Bedetheque.com ↗"):
            assert txt in cards, (txt, cards)
        # Bibliographie Bedetheque : séries absentes de la bibliothèque (issue #33).
        other = page.locator("[data-testid=author-other-series]")
        assert other.count() == 2
        assert "Dragon Ball ↗" in other.first.inner_text() and "1993 à 2019" in other.first.inner_text()
        assert other.first.get_attribute("href") == BIBLIO[0]["url"] and other.first.get_attribute("target") == "_blank"
        # Plus de crédits Wikimédia affichés (issue #34).
        assert "Source :" not in page.locator(".author-main").inner_text()
        assert "Photo :" not in page.locator(".author-main").inner_text()
        # Boutons comme sur une série : « Éditer » + icônes.
        assert "NAISSANCE" in cards.upper() and "\nNÉ\n" not in cards.upper()
        assert page.get_by_role("button", name="Actualiser la fiche").is_visible()
        short = len(bio_box.locator(".author-bio-text").inner_text())
        bio_box.get_by_role("button", name="Lire la suite").click()
        assert len(bio_box.locator(".author-bio-text").inner_text()) > short
        page.locator(".author-main").screenshot(path="e2e/artifacts/fiche-auteur-en-ligne.png")

        # Photo sur la page Auteurs et dans la recherche.
        goto(page, "/authors")
        # Grille par défaut (issue #37) : photo, rôle et chiffres sur la carte.
        card = page.locator("[data-testid=person-card]", has_text="Akira Toriyama")
        card.locator("[data-testid=author-card-photo]").wait_for()
        assert "Scénario et dessin" in card.inner_text() and "1 série" in card.inner_text()
        page.locator(".authors-main").screenshot(path="e2e/artifacts/auteurs-grille.png")
        # Bascule en liste, mémorisée au rechargement ; l'onglet Éditeurs reste en grille.
        page.get_by_role("button", name="Liste", exact=True).click()
        page.locator("tr.author-row", has_text="Akira Toriyama").locator("[data-testid=author-thumb]").wait_for()
        page.reload()
        page.locator("tr.author-row", has_text="Akira Toriyama").wait_for()
        page.get_by_role("button", name="Éditeurs").click()
        assert page.get_by_role("button", name="Grille", exact=True).get_attribute("aria-pressed") == "true"
        page.locator(".authors-tab", has_text="Auteurs").click()
        page.get_by_role("button", name="Grille", exact=True).click()
        page.locator("[data-testid=authors-grid]").wait_for()
        page.keyboard.press("Control+k")
        page.keyboard.type("toriyama")
        page.locator("[data-testid=search-author-photo]").first.wait_for()
        page.keyboard.press("Escape")

        # « Éditer la fiche » : biographie, lien Bedetheque, photo retirée.
        goto(page, "/authors/Akira%20Toriyama")
        page.get_by_role("button", name="Éditer").click()
        box = page.locator("[data-testid=author-edit]")
        box.wait_for()
        assert box.locator("#ae-wikipedia").input_value() == "https://fr.wikipedia.org/wiki/Akira_Toriyama"
        assert box.locator("#ae-birth").input_value() == "1955-04-05"
        assert box.locator("#ae-gender").count() == 0  # plus de champ « Accord »
        # Un seul « Importer » pour les deux liens (issue #42) : actif dès qu'un lien est saisi.
        assert box.locator("[data-testid=import-fiches]").count() == 1
        assert box.locator("[data-testid=import-wikipedia], [data-testid=import-bedetheque]").count() == 0
        assert box.locator("#ae-bedetheque").input_value() == BDT
        box.locator("#ae-wikipedia").fill("")
        box.locator("#ae-bedetheque").fill("")
        assert box.locator("[data-testid=import-fiches]").is_disabled()
        box.locator("#ae-bio").fill("Biographie écrite à la main.")
        box.locator("#ae-bedetheque").fill("https://www.bedetheque.com/auteur-5837-BD-Toriyama-Akira.html")
        assert box.locator("[data-testid=import-fiches]").is_enabled()
        box.locator("#ae-wikipedia").fill("https://fr.wikipedia.org/wiki/Akira_Toriyama")
        box.locator("#ae-photo").fill("")
        page.wait_for_timeout(500)
        box.screenshot(path="e2e/artifacts/fiche-auteur-edition.png")
        box.get_by_role("button", name="Enregistrer").click()
        page.get_by_text("Biographie écrite à la main.").wait_for()
        assert "Bedetheque.com ↗" in page.locator("[data-testid=author-cards]").inner_text()
        assert page.locator("[data-testid=author-photo]").count() == 0
    finally:
        _set_credits(page, tome["id"], "", "")
        con = sqlite3.connect(data / "db.sqlite")
        con.execute("delete from author_profiles where name_key = 'akira toriyama'")
        con.commit()
        con.close()
