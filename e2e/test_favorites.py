"""Favoris : cœur sur les cartes et les fiches, menu « ⋯ », section Favoris du menu de
gauche (menu déplié et réduit), filtre de la page Albums, rangée de l'accueil."""
from helpers import goto, menu, in_viewport


def _clear_favorites(page):
    fav = page.request.get("/api/favorites").json()
    for sid in fav["series_ids"]:
        page.request.delete(f"/api/favorites/series/{sid}")
    for tid in fav["tome_ids"]:
        page.request.delete(f"/api/favorites/tomes/{tid}")


def test_favoris(page):
    page.set_viewport_size({"width": 1280, "height": 900})
    goto(page, "/series")
    _clear_favorites(page)
    page.reload()
    page.locator(".series-card").first.wait_for()
    sidebar = page.locator(".sidebar")
    assert sidebar.locator(".nav-section-title", has_text="Favoris").count() == 0

    try:
        # Carte série : cœur invisible au repos, visible au survol, plein une fois cliqué.
        card = page.locator(".series-card").first
        name = card.locator(".series-name").inner_text().strip()
        heart = card.locator("[data-testid=favorite-btn]")
        assert heart.evaluate("e => getComputedStyle(e).opacity") == "0"
        card.hover()
        heart.click()
        page.locator(".series-card").first.locator(".fav-btn-on").wait_for()
        page.mouse.move(5, 5)
        page.wait_for_timeout(350)
        card.screenshot(path="e2e/artifacts/favori-carte.png")

        # Menu de gauche : section Favoris avec la série.
        sidebar.locator(".nav-section-title", has_text="Favoris").wait_for()
        link = sidebar.locator("[data-testid=fav-series-link]")
        assert link.count() == 1 and name in link.inner_text()

        # Menu « ⋯ » de la carte : propose de retirer.
        page.mouse.move(5, 5)
        card.hover()
        card.locator("button[aria-label=\"Plus d'options\"]").click()
        assert in_viewport(menu(page))
        assert menu(page).get_by_text("Retirer des favoris").count() == 1
        page.keyboard.press("Escape")

        # Fiche série : cœur du bandeau déjà actif ; cœur sur un album.
        link.click()
        page.wait_for_url("**/series/*")
        page.locator(".fav-btn-hero.fav-btn-on").wait_for()
        # Une seule entrée surlignée : la série favorite, pas aussi « Séries ».
        assert sidebar.locator(".nav-item-active").count() == 1
        assert "nav-item-active" in (link.get_attribute("class") or "")
        tome = page.locator(".tome-card").first
        tome.hover()
        tome.locator("[data-testid=favorite-btn]").click()
        tome.locator(".fav-btn-on").wait_for()
        page.locator(".series-action-btns").screenshot(path="e2e/artifacts/favori-bandeau.png")

        books = sidebar.locator("[data-testid=fav-books-link]")
        books.wait_for()
        assert books.locator(".nav-count").inner_text().strip() == "1"
        sidebar.screenshot(path="e2e/artifacts/sidebar-favoris.png")

        # « Albums favoris » : page Albums filtrée sur l'album.
        books.click()
        page.wait_for_url("**/books?favorites=1")
        page.locator(".book-card").first.wait_for()
        assert page.locator(".book-card").count() == 1
        assert page.locator(".book-card .fav-btn-on").count() == 1

        # Menu réduit : miniatures seules, pas de libellé.
        page.locator(".topbar-toggle").click()
        page.locator(".sidebar.sidebar-collapsed").wait_for()
        assert sidebar.locator("[data-testid=fav-series-link] .fav-nav-thumb").count() == 1
        assert sidebar.locator("[data-testid=fav-series-link] .nav-label").count() == 0
        page.locator(".topbar-toggle").click()
        page.locator(".sidebar:not(.sidebar-collapsed)").wait_for()

        # Accueil : rangée « Vos favoris ».
        goto(page, "/")
        row = page.locator("[data-testid=home-favorites]")
        row.wait_for()
        assert name in row.inner_text()

        # Retirer depuis la fiche : la section disparaît une fois tout retiré.
        row.locator(".scroll-card").first.click()
        page.wait_for_url("**/series/*")
        page.locator(".fav-btn-hero.fav-btn-on").click()
        page.locator(".fav-btn-hero:not(.fav-btn-on)").wait_for()
        assert sidebar.locator("[data-testid=fav-series-link]").count() == 0
    finally:
        _clear_favorites(page)
