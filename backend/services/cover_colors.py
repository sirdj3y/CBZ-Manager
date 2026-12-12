"""Couleur dominante des couvertures, stockée dans Tome.cover_color (« #rrggbb », ou ""
si l'image est inexploitable) : dos d'albums sur les cartes de série (issue #20).

Même méthode que frontend/src/utils/dominantColor.js (teinte des bandeaux des fiches) :
histogramme de couleurs quantifiées, en favorisant les teintes saturées ni trop claires ni
trop sombres, plutôt qu'une moyenne qui tire tout vers un gris-brun terne.

Calculée depuis la couverture déjà en cache (cover_cache.get_cover_path), jamais en
rouvrant l'archive : en tâche de fond au démarrage et après chaque scan."""
import asyncio
import colorsys
from pathlib import Path

from PIL import Image
from sqlalchemy import select, update

from ..database import AsyncSessionLocal
from ..models.db_models import Tome
from .cover_cache import get_cover_path

SAMPLE_SIZE = 32
BUCKET_STEP = 24


def dominant_color(path: Path) -> str:
    """« #rrggbb », ou "" si l'image ne peut pas être lue."""
    try:
        with Image.open(path) as img:
            img = img.convert("RGB").resize((SAMPLE_SIZE, SAMPLE_SIZE))
            pixels = list(img.getdata())
    except Exception:
        return ""
    buckets: dict[tuple[int, int, int], list[int]] = {}
    for r, g, b in pixels:
        key = (r // BUCKET_STEP, g // BUCKET_STEP, b // BUCKET_STEP)
        acc = buckets.setdefault(key, [0, 0, 0, 0])
        acc[0] += 1; acc[1] += r; acc[2] += g; acc[3] += b
    best, best_score = None, -1.0
    for count, rs, gs, bs in buckets.values():
        r, g, b = rs / count, gs / count, bs / count
        _h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        score = count * (0.15 + s * 0.85) * max(0.15, 1 - abs(l - 0.5) * 1.4)
        if score > best_score:
            best, best_score = (r, g, b), score
    if best is None:
        return ""
    return "#{:02x}{:02x}{:02x}".format(*(round(c) for c in best))


_lock = asyncio.Lock()


async def fill_missing_cover_colors(batch: int = 200) -> int:
    """Calcule la couleur des albums qui n'en ont pas encore et dont la couverture est en
    cache. Retourne le nombre d'albums traités. Un seul passage à la fois (démarrage et fin
    de scan peuvent se chevaucher)."""
    done = 0
    async with _lock:
        last_id = 0
        while True:
            async with AsyncSessionLocal() as db:
                ids = (await db.execute(
                    select(Tome.id).where(Tome.cover_color.is_(None), Tome.id > last_id)
                    .order_by(Tome.id).limit(batch)
                )).scalars().all()
                if not ids:
                    break
                last_id = ids[-1]
                colors = {}
                for tid in ids:
                    path = get_cover_path(tid)
                    if path.exists():  # sinon : plus tard, une fois la couverture générée
                        colors[tid] = await asyncio.to_thread(dominant_color, path)
                for tid, color in colors.items():
                    await db.execute(update(Tome).where(Tome.id == tid).values(cover_color=color))
                await db.commit()
                done += len(colors)
    return done
