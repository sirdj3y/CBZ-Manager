"""Récupération en tâche de fond des fiches auteur manquantes (issue #35).

Déclenchée au démarrage, à la fin d'un scan et dès qu'un album est ajouté ou ses métadonnées
réécrites (nouvel auteur possible) : `request()` programme un passage 30 s plus tard (les
appels rapprochés, un par fichier pendant un scan, n'en font qu'un). Le passage cherche les
noms de Writer/Penciller sans fiche et les récupère un par un via author_profiles.lookup
(http_client.WIKIMEDIA, rythme 0,5 s). Si Wikimédia ne répond pas, il s'arrête sans rien
enregistrer pour l'auteur en cours ; le prochain déclenchement reprendra là.
"""
from __future__ import annotations

import asyncio
import logging

from sqlalchemy import or_, select

from ..config import settings
from . import author_profiles as svc
from .http_client import ServiceError

log = logging.getLogger(__name__)

DELAY = 30.0
_timer: asyncio.TimerHandle | None = None
_task: asyncio.Task | None = None
_again = False


def enabled() -> bool:
    return settings.AUTHOR_ONLINE_LOOKUP and settings.AUTHOR_AUTO_FETCH


def request(delay: float = DELAY) -> None:
    """Demande un passage (sans effet hors boucle asyncio ou si désactivé)."""
    global _timer, _again
    if not enabled():
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    if _task is not None and not _task.done():
        _again = True  # un passage tourne : on en refera un juste après
        return
    if _timer is not None:
        _timer.cancel()
    _timer = loop.call_later(delay, _start)


def _start() -> None:
    global _task, _timer
    _timer = None
    _task = asyncio.get_running_loop().create_task(_run())


async def missing_authors(db) -> list[str]:
    """Noms d'auteurs (Writer/Penciller) sans fiche, une orthographe par auteur."""
    from ..models.db_models import AuthorProfile, Metadata
    known = set((await db.execute(select(AuthorProfile.name_key))).scalars().all())
    rows = (await db.execute(select(Metadata.Writer, Metadata.Penciller).distinct()
                             .where(or_(Metadata.Writer.isnot(None), Metadata.Penciller.isnot(None))))).all()
    out: dict[str, str] = {}
    for row in rows:
        for field in row:
            for n in (field or "").split(","):
                n = n.strip()
                k = svc.name_key(n)
                if k and k not in known and k not in out:
                    out[k] = n
    return sorted(out.values(), key=str.lower)


async def fetch_missing() -> dict:
    """Un passage complet. Renvoie {"found", "not_found", "stopped"}."""
    from ..database import AsyncSessionLocal
    from .activity import log as activity_log
    stats = {"found": 0, "not_found": 0, "stopped": False}
    async with AsyncSessionLocal() as db:
        names = await missing_authors(db)
        if not names:
            return stats
        log.info("Fiches auteur : %d à récupérer", len(names))
        for name in names:
            try:
                data = await svc.lookup(name)
            except ServiceError as e:
                log.warning("Fiches auteur : arrêt (%s), reprise au prochain déclenchement", e.message)
                stats["stopped"] = True
                break
            except Exception:  # article mal formé, etc. : on passe à l'auteur suivant
                log.exception("Fiche auteur « %s » ignorée", name)
                continue
            await svc.save_lookup(db, name, data)
            stats["found" if data.get("status") == "found" else "not_found"] += 1
        msg = f"Fiches auteur récupérées : {stats['found']} trouvées, {stats['not_found']} sans fiche"
        if stats["stopped"]:
            msg += " (interrompu : Wikipédia ne répond pas, reprise au prochain scan)"
        await activity_log(db, "author_profiles", msg, status="error" if stats["stopped"] else "ok")
        await db.commit()
    return stats


async def _run() -> None:
    global _again
    try:
        await fetch_missing()
    except Exception:
        log.exception("Récupération des fiches auteur échouée")
    finally:
        if _again:
            _again = False
            request()
