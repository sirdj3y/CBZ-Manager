"""Page Statistiques : onglets Bibliothèque / Ma lecture."""
from helpers import goto


def test_compteurs_apres_changement_d_onglet(page):
    """Revenir sur « Bibliothèque » après « Ma lecture » relance les compteurs animés
    (ils restaient bloqués à 0)."""
    goto(page, "/")
    expected = str(page.request.get("/api/stats").json()["series_count"])
    goto(page, "/stats")
    kpi = page.locator(".kpi-value").first
    page.wait_for_function("el => el.textContent.trim() !== '0'", arg=kpi.element_handle())
    page.get_by_role("button", name="Ma lecture", exact=True).click()
    page.get_by_role("button", name="Bibliothèque", exact=True).click()
    kpi = page.locator(".kpi-value").first
    kpi.wait_for()
    page.wait_for_function("([el, v]) => el.textContent.trim() === v", arg=[kpi.element_handle(), expected], timeout=5000)
