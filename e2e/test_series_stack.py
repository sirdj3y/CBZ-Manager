"""Cartes de série : pile au repos, couvertures qui défilent au survol (issue #20)."""
from helpers import goto


def _card(page, name):
    return page.locator(".series-card", has=page.locator(".series-name", has_text=name)).first


def _cover_src(card):
    return card.locator(".series-cover-img:not(.series-cover-under)").get_attribute("src")


def test_pile_selon_le_nombre_d_albums(page):
    goto(page, "/series")
    _card(page, "Horimiya").wait_for()
    assert _card(page, "Horimiya").locator(".series-stack").count() == 2   # 4 albums
    assert _card(page, "Akira").locator(".series-stack").count() == 1      # 2 albums
    assert _card(page, "Blacksad").locator(".series-stack").count() == 0   # album seul

    card = _card(page, "Horimiya")
    box = card.bounding_box()
    for i in range(2):
        s = card.locator(".series-stack").nth(i).bounding_box()
        # Les feuillets dépassent au-dessus de la carte, jamais sur les côtés.
        assert s["y"] < box["y"]
        assert s["x"] > box["x"] and s["x"] + s["width"] < box["x"] + box["width"]


def test_couvertures_qui_defilent_au_survol(page):
    page.set_viewport_size({"width": 1280, "height": 900})
    goto(page, "/series")
    card = _card(page, "Horimiya")
    card.locator(".series-cover-img").wait_for()
    first = _cover_src(card)

    card.locator(".series-cover").hover()
    card.locator(".series-page-turn").wait_for(state="attached", timeout=3000)
    page.screenshot(path="e2e/artifacts/series-page-turn.png")
    for _ in range(30):
        if _cover_src(card) != first:
            break
        page.wait_for_timeout(100)
    assert _cover_src(card) != first, "la couverture suivante doit s'afficher"

    # La souris s'en va : retour à la couverture principale.
    page.mouse.move(5, 880)
    page.wait_for_timeout(200)
    assert _cover_src(card) == first


def test_rien_ne_defile_pour_un_album_seul(page):
    goto(page, "/series")
    card = _card(page, "Blacksad")
    card.locator(".series-cover").hover()
    page.wait_for_timeout(1200)
    assert card.locator(".series-page-turn").count() == 0
