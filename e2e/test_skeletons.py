"""Squelettes de chargement (issue #18) : cartes grisées tant que l'API n'a pas répondu,
remplacées par les vraies cartes ensuite, jamais « Bibliothèque vide » entre les deux."""
import re

import pytest


def _hold(page, pattern):
    """Retient les réponses dont l'URL correspond à `pattern` jusqu'à `release()`."""
    held, released = [], []

    def handler(route):
        if released:
            route.continue_()
        else:
            held.append(route)

    page.route(re.compile(pattern), handler)

    def release():
        released.append(True)
        for r in held:
            r.continue_()
    return release


@pytest.mark.parametrize("path, api, card", [
    ("/series", r"/api/series(\?|$)", ".series-card"),
    ("/books", r"/api/tomes(\?|$)", ".book-card"),
    ("/", r"/api/series(\?|$)", ".scroll-row .scroll-card, .scroll-row .continue-card, .series-card"),
])
def test_squelettes_pendant_le_chargement(page, path, api, card):
    release = _hold(page, api)
    page.goto(path)
    skeleton = page.locator('[data-testid="skeleton"]').first
    skeleton.wait_for(state="visible", timeout=5000)
    assert skeleton.locator(".sk-card").count() > 0
    assert page.get_by_text("Bibliothèque vide").count() == 0
    # Les cartes grisées ont la taille des vraies cartes (ratio de couverture 0,71).
    box = skeleton.locator(".sk-cover").first.bounding_box()
    assert abs(box["width"] / box["height"] - 0.71) < 0.02

    release()
    page.locator(card).first.wait_for(state="visible", timeout=10000)
    assert page.locator('[data-testid="skeleton"]').count() == 0


def test_squelette_fiche_serie(page):
    page.goto("/series")
    page.locator(".series-card").first.wait_for()
    href_id = page.evaluate("() => fetch('/api/series').then(r => r.json()).then(d => d[0].id)")
    release = _hold(page, rf"/api/series/{href_id}(\?|$)")
    page.goto(f"/series/{href_id}")
    page.locator('[data-testid="skeleton"]').first.wait_for(state="visible", timeout=5000)
    release()
    page.locator(".series-hero").wait_for(timeout=10000)
    assert page.locator('[data-testid="skeleton"]').count() == 0
