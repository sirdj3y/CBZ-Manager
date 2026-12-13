"""Menu de gauche : sections titrées (#26), puis remaniement (#28) — section Listes, sections
repliables mémorisées, bouton Importer, entrées compactes en pastille, compteurs discrets,
puis compte remis dans la barre du haut."""
from helpers import gone, goto, menu, in_viewport


def _titles(page):
    names = [t.strip().upper() for t in page.locator(".sidebar .nav-section-title").all_inner_texts()]
    # « Favoris » n'apparaît qu'avec au moins un favori (voir test_favorites.py).
    return [n for n in names if n != "FAVORIS"]


def test_sections_du_menu(page):
    page.set_viewport_size({"width": 1280, "height": 900})
    goto(page, "/")
    page.evaluate("localStorage.removeItem('cmw-sidebar-folded')")
    page.reload()
    page.locator(".topbar").wait_for()
    sidebar = page.locator(".sidebar")
    # Bloc de navigation principal sans titre, blocs séparés par un trait pleine largeur.
    assert _titles(page) == ["LISTES", "OUTILS"]
    assert sidebar.locator(".nav-block-sep").count() >= 2
    sidebar.screenshot(path="e2e/artifacts/sidebar-sections.png")

    # Importer : icône de la barre du haut, plus dans le menu de gauche.
    assert page.locator(".topbar [data-testid=topbar-import]").count() == 1
    assert sidebar.get_by_text("Importer").count() == 0
    # Nombre de résultats affiché à côté de chaque liste.
    assert sidebar.locator(".smart-list-row-section .nav-count-list").count() >= 1

    # Entrées en pastille (~40 px), la page active cernée d'un fin contour.
    item = sidebar.locator(".nav-item", has_text="Accueil")
    box = item.bounding_box()
    assert 36 <= box["height"] <= 42
    style = item.evaluate("e => [getComputedStyle(e).borderRadius, getComputedStyle(e).boxShadow]")
    assert style[0] != "0px" and style[1] != "none"

    # Section repliable, état mémorisé après rechargement.
    stats = sidebar.locator(".nav-item", has_text="Statistiques")
    assert stats.count() == 1
    sidebar.locator(".nav-section-toggle", has_text="Outils").click()
    assert stats.count() == 0
    page.reload()
    page.locator(".topbar").wait_for()
    assert sidebar.locator(".nav-item", has_text="Statistiques").count() == 0
    sidebar.locator(".nav-section-toggle", has_text="Outils").click()
    sidebar.locator(".nav-item", has_text="Statistiques").wait_for()

    # Entrées en graisse normale (titres jugés trop gros et gras), page active en demi-gras.
    w = sidebar.locator(".nav-item", has_text="Séries").evaluate("e => [getComputedStyle(e).fontWeight, getComputedStyle(e).fontSize]")
    assert w == ["400", "14px"]

    # Compte dans la barre du haut, pas dans le menu de gauche.
    assert sidebar.locator("button[aria-label='Mon compte']").count() == 0
    page.locator(".topbar button[aria-label='Mon compte']").click()
    assert in_viewport(menu(page))
    page.keyboard.press("Escape")

    # Menu réduit : pas de texte, des séparateurs, l'icône des listes ouvre un popover.
    page.locator(".topbar-toggle").click()
    page.locator(".sidebar.sidebar-collapsed").wait_for()
    assert page.locator(".sidebar .nav-section-title").count() == 0
    assert page.locator(".sidebar-nav .nav-block-sep").count() >= 2
    sidebar.locator(".smart-lists-toggle").click()
    assert in_viewport(page.locator(".smart-lists-flyout"))
    page.keyboard.press("Escape")
    sidebar.screenshot(path="e2e/artifacts/sidebar-reduit.png")
    page.locator(".topbar-toggle").click()  # remet le menu déplié pour les autres tests
    page.locator(".sidebar:not(.sidebar-collapsed)").wait_for()


def test_nombres_des_listes_alignes(page):
    """Les nombres des listes s'alignent sur ceux de Séries/Albums/Auteurs ; le « ⋮ » prend
    la place du nombre au survol et ouvre bien son menu."""
    page.set_viewport_size({"width": 1280, "height": 900})
    goto(page, "/")
    series_count = page.locator(".nav-item", has_text="Séries").locator(".nav-count")
    row = page.locator(".smart-list-row-section").first
    row.wait_for()
    list_count = row.locator(".nav-count-list")
    right = lambda loc: (lambda b: b["x"] + b["width"])(loc.bounding_box())
    assert abs(right(series_count) - right(list_count)) <= 1, (right(series_count), right(list_count))
    # Le « + » de « Nouvelle liste » est centré au-dessus des nombres.
    center = lambda loc: (lambda b: b["x"] + b["width"] / 2)(loc.bounding_box())
    plus = page.get_by_role("button", name="Nouvelle liste", exact=True)
    assert abs(center(plus) - center(list_count)) <= 1, (center(plus), center(list_count))
    page.locator(".sidebar").screenshot(path="e2e/artifacts/menu-listes-alignees.png")
    row.hover()
    assert not list_count.is_visible()
    row.get_by_role("button", name="Options").click()
    assert in_viewport(menu(page))
    assert menu(page).get_by_text("Dupliquer").count() == 1
    page.keyboard.press("Escape")
    assert gone(menu(page))
