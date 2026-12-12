"""Bandeaux de l'accueil, des fiches série et album : plus de trame de points (issue #21)."""
from helpers import goto, open_first_series

NO_HALFTONE = "!document.querySelector('[class*=halftone]')"


def test_bandeaux_sans_trame(page):
    goto(page, "/")
    page.locator(".home-hero").wait_for()
    assert page.evaluate(NO_HALFTONE)

    open_first_series(page)
    page.locator(".series-hero").wait_for()
    assert page.evaluate(NO_HALFTONE)

    tome_id = page.evaluate("() => fetch('/api/tomes').then(r => r.json()).then(d => d[0].id)")
    goto(page, f"/tomes/{tome_id}")
    page.locator(".tome-hero").wait_for()
    assert page.evaluate(NO_HALFTONE)
