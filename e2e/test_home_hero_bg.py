"""Bandeau de l'accueil : le fond d'un slide ne passe jamais par l'image par défaut
(celle des séries sans fond, comme « One shot ») pendant son téléchargement."""
import io

from PIL import Image

from helpers import goto
from test_skeletons import _hold


def _png(color):
    buf = io.BytesIO()
    Image.new("RGB", (1600, 400), color).save(buf, "PNG")
    return buf.getvalue()


def _visible_layers(page):
    return page.evaluate("""() => [...document.querySelectorAll('.home-hero-bg-img')]
        .filter(i => getComputedStyle(i).opacity !== '0').map(i => i.dataset.bg)""")


def _default_visible(page):
    """L'image par défaut est-elle visible dans le fond du bandeau, quelle que soit la façon
    dont elle est posée (img ou background-image CSS) ?"""
    return page.evaluate("""() => [...document.querySelectorAll('.home-hero-bg-clip *')].some(el => {
        const st = getComputedStyle(el)
        if (st.opacity === '0') return false
        const src = el.tagName === 'IMG' ? el.currentSrc || el.src : st.backgroundImage
        return (src || '').includes('home-hero-default-bg')
    })""")


def test_fond_sans_passer_par_le_defaut(page):
    page.set_viewport_size({"width": 1600, "height": 900})
    goto(page, "/")
    series = page.evaluate("() => fetch('/api/series').then(r => r.json())")
    for i, s in enumerate(series):
        resp = page.request.post(f"/api/series/{s['id']}/hero/background", multipart={
            "file": {"name": "bg.png", "mimeType": "image/png", "buffer": _png((40 + 60 * i, 90, 160))},
        })
        assert resp.ok, resp.text()

    release = _hold(page, r"/hero/background")
    page.goto("/")
    page.locator(".home-hero").wait_for()
    page.wait_for_timeout(300)
    # Fond de la série en cours de téléchargement : rien d'autre ne s'affiche à sa place.
    assert _visible_layers(page) == []
    assert not _default_visible(page), "l'image par défaut ne doit pas s'intercaler"

    release()
    page.wait_for_timeout(600)
    assert _visible_layers(page) == ["series"]

    # Slide suivant, fond retenu : l'ancien reste affiché, pas l'image par défaut.
    release = _hold(page, r"/hero/background")
    page.locator(".home-hero").hover()
    page.locator(".hero-arrow-right").click()
    page.wait_for_timeout(300)
    assert _visible_layers(page) == ["series"]
    assert not _default_visible(page), "l'image par défaut ne doit pas s'intercaler"
    release()
    page.wait_for_timeout(600)
    assert _visible_layers(page) == ["series"]
