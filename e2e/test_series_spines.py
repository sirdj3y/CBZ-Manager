"""Cartes de série : étagère des dos d'albums (issue #20)."""
from helpers import goto


def _card(page, name):
    return page.locator(".series-card", has=page.locator(".series-name", has_text=name)).first


def test_un_dos_par_album(page):
    page.set_viewport_size({"width": 1280, "height": 900})
    goto(page, "/series")
    _card(page, "Horimiya").locator(".series-spine").first.wait_for()
    assert _card(page, "Horimiya").locator(".series-spine").count() == 4
    assert _card(page, "Akira").locator(".series-spine").count() == 2
    # Album seul : pas d'étagère, c'est ce qui le distingue d'une série.
    assert _card(page, "Blacksad").locator(".series-spines").count() == 0

    # Tout reste dans la carte : rien ne déborde sur les voisines.
    card = _card(page, "Horimiya")
    box = card.bounding_box()
    shelf = card.locator(".series-spines").bounding_box()
    assert shelf["x"] >= box["x"] and shelf["x"] + shelf["width"] <= box["x"] + box["width"]
    assert shelf["y"] >= box["y"] and shelf["y"] + shelf["height"] <= box["y"] + box["height"]
    page.screenshot(path="e2e/artifacts/series-spines.png")
