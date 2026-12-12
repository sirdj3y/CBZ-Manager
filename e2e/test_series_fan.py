"""Cartes de série : éventail de couvertures au survol (issue #20)."""
from helpers import goto


def _card(page, name):
    return page.locator(".series-card", has=page.locator(".series-name", has_text=name)).first


def test_eventail_au_survol(page):
    page.set_viewport_size({"width": 1280, "height": 900})
    goto(page, "/series")
    card = _card(page, "Horimiya")  # 4 albums
    card.wait_for()
    # Rien n'est chargé tant que la carte n'a pas été survolée.
    assert card.locator(".series-fan").count() == 0

    card.locator(".series-cover").hover()
    fans = card.locator(".series-fan")
    fans.first.wait_for(state="attached")
    assert fans.count() == 2
    page.wait_for_timeout(500)  # fin de la transition
    cover = card.locator(".series-cover").bounding_box()
    left, right = fans.nth(0).bounding_box(), fans.nth(1).bounding_box()
    # Les deux couvertures dépassent nettement de part et d'autre de la principale
    # (au moins un quart de sa largeur : à 10 %, elles semblaient cachées).
    w = cover["width"]
    assert left["x"] < cover["x"] - 0.25 * w
    assert right["x"] + right["width"] > cover["x"] + 1.25 * w
    page.screenshot(path="e2e/artifacts/series-fan.png")

    # La souris s'en va : l'éventail se referme.
    page.mouse.move(5, 880)
    page.wait_for_timeout(500)
    assert abs(fans.nth(0).bounding_box()["x"] - cover["x"]) < 2


def test_pas_d_eventail_pour_un_seul_album(page):
    goto(page, "/series")
    card = _card(page, "Blacksad")
    card.locator(".series-cover").hover()
    page.wait_for_timeout(300)
    assert card.locator(".series-fan").count() == 0


def test_un_seul_apercu_pour_deux_albums(page):
    goto(page, "/series")
    card = _card(page, "Akira")
    card.locator(".series-cover").hover()
    card.locator(".series-fan").first.wait_for(state="attached")
    assert card.locator(".series-fan-right").count() == 1
