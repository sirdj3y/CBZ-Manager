"""Menu de gauche : sections titrées (issue #26)."""
from helpers import goto


def test_sections_du_menu(page):
    page.set_viewport_size({"width": 1280, "height": 900})
    goto(page, "/")
    titles = page.locator(".sidebar .nav-section-title")
    # « Favoris » n'apparaît qu'avec au moins un favori (voir test_favorites.py).
    names = [t.strip().upper() for t in titles.all_inner_texts()]
    assert [n for n in names if n != "FAVORIS"] == ["BIBLIOTHÈQUE", "OUTILS"]
    page.locator(".sidebar").screenshot(path="e2e/artifacts/sidebar-sections.png")

    # Ordre : Bibliothèque avant Accueil, Outils juste avant Albums manquants.
    order = page.evaluate("""() => [...document.querySelectorAll('.sidebar-nav > *')]
        .map(e => e.classList.contains('nav-section-title') ? '#' + e.textContent.trim() : (e.textContent || '').trim())
        .filter(Boolean)""")
    assert order[0] == "#Bibliothèque" and order[1].startswith("Accueil")
    i = order.index("#Outils")
    assert order[i + 1].startswith("Albums manquants")

    # Menu réduit : pas de texte, un fin séparateur à la place du titre Outils.
    page.locator(".topbar-toggle").click()
    page.locator(".sidebar.sidebar-collapsed").wait_for()
    assert titles.count() == 0
    assert page.locator(".sidebar-nav .nav-divider").count() >= 1
    page.locator(".topbar-toggle").click()  # remet le menu déplié pour les autres tests
    page.locator(".sidebar:not(.sidebar-collapsed)").wait_for()
