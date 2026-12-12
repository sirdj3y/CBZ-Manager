"""Page Mon compte : avatars prédéfinis toujours sur 2 lignes (bureau)."""
from helpers import goto


def test_avatars_sur_deux_lignes(page):
    page.set_viewport_size({"width": 1280, "height": 900})
    goto(page, "/account")
    grid = page.locator(".preset-grid")
    grid.wait_for()
    btns = grid.locator(".preset-btn")
    btns.first.wait_for()
    rows = {round(b.bounding_box()["y"]) for b in btns.all()}
    assert len(rows) == 2
    grid.screenshot(path="e2e/artifacts/avatars-grille.png")
