"""Étagère des cartes de série (issue #20) : couleur dominante de chaque album, exposée par
/api/series dans l'ordre des tomes."""
import re

from PIL import Image

from backend.routers.library import _preview_number_key
from backend.services.cover_colors import dominant_color


def test_ordre_numerique_des_tomes():
    numbers = ["10", "2", "HS1", None, "1.5", "1"]
    assert sorted(numbers, key=_preview_number_key) == ["1", "1.5", "2", "10", None, "HS1"]


def test_couleur_dominante_favorise_la_teinte_saturee(tmp_path):
    # Fond blanc majoritaire, bande rouge : c'est le rouge qui représente la couverture.
    img = Image.new("RGB", (100, 150), (250, 250, 250))
    img.paste((200, 30, 30), (0, 0, 100, 50))
    path = tmp_path / "c.jpg"
    img.save(path)
    r, g, b = (int(dominant_color(path)[i:i + 2], 16) for i in (1, 3, 5))
    assert r > 150 and g < 80 and b < 80


def test_couleur_image_illisible(tmp_path):
    bad = tmp_path / "x.jpg"
    bad.write_bytes(b"pas une image")
    assert dominant_color(bad) == ""


def test_couleurs_des_dos_par_serie(scanned):
    series = {s["name"]: s for s in scanned.get("/api/series").json()}
    colors = series["Akira"]["spine_colors"]
    assert len(colors) == 2
    assert all(re.fullmatch(r"#[0-9a-f]{6}", c) for c in colors), colors
