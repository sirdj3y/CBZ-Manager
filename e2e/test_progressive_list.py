"""Pages Albums et Séries : cartes rendues par lots au défilement (issue #19)."""
import json
import re

import pytest

N = 300
BATCH = 60


def _inflate(page, pattern):
    """Multiplie la réponse de l'API jusqu'à N entrées (ids uniques) pour simuler une grande bibliothèque."""
    def handler(route):
        data = route.fetch().json()
        big = []
        for i in range(N):
            item = dict(data[i % len(data)])
            item["id"] = 100000 + i
            big.append(item)
        route.fulfill(status=200, content_type="application/json", body=json.dumps(big))
    page.route(re.compile(pattern), handler)


def _scroll_to_end(page, selector, expected):
    for _ in range(30):
        if page.locator(selector).count() >= expected:
            break
        page.mouse.wheel(0, 20000)
        page.wait_for_timeout(150)
    return page.locator(selector).count()


@pytest.mark.parametrize("path, api, card", [
    ("/books", r"/api/tomes(\?|$)", ".book-card"),
    ("/series", r"/api/series(\?|$)", ".series-card"),
])
def test_rendu_par_lots(page, path, api, card):
    _inflate(page, api)
    page.goto(path)
    page.locator(card).first.wait_for()
    page.wait_for_timeout(300)
    first = page.locator(card).count()
    assert BATCH <= first < N, f"le premier rendu doit être partiel ({first} cartes)"
    # Le compteur de la barre d'outils reste celui de la liste complète.
    assert page.locator(".subbar-count").inner_text().strip() == str(N)

    assert _scroll_to_end(page, card, N) == N, "toutes les cartes doivent finir par s'afficher"
    assert page.locator(".list-sentinel").count() == 0

    # Changer de filtre (une lettre, puis TOUT) repart du premier lot.
    page.evaluate("window.scrollTo(0, 0)")
    page.locator(".alpha-btn", has_text="Z").first.click()
    page.locator(".alpha-btn", has_text="TOUT").first.click()
    page.wait_for_timeout(300)
    assert page.locator(card).count() < N, "le filtre doit ramener au premier lot"
