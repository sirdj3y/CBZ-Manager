"""Fiche auteur (issue #31) : construite depuis les métadonnées des albums."""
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
        page.locator(".author-main").screenshot(path="e2e/artifacts/fiche-auteur.png")

        # Collaborateur → sa propre fiche.
        page.locator("[data-testid=author-collab]", has_text=AMI).click()
        page.wait_for_url("**/authors/Dessin%20Ami")
        assert "Dessinateur" in page.locator("[data-testid=author-head]").inner_text()

        # « Voir ses albums » → page Albums filtrée.
        page.get_by_role("button", name="Voir ses albums").click()
        page.wait_for_url("**/books?**")
        page.locator(".book-card").first.wait_for()
        assert page.locator(".book-card").count() == 1

        # Fiche album : chaque nom crédité mène à sa fiche.
        goto(page, f"/tomes/{first['id']}")
        page.locator(".tome-credit-value", has_text=AMI).click()
        page.wait_for_url("**/authors/Dessin%20Ami")
    finally:
        _set_credits(page, first["id"], "", "")
        _set_credits(page, second["id"], "", "")
