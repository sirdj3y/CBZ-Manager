"""Récupération en tâche de fond des fiches auteur (issue #35) et éditeur (issue #36) manquantes.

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
from . import publisher_profiles as psvc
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


async def missing_publishers(db) -> list[str]:
    """Éditeurs (Metadata.Publisher) sans fiche, une orthographe par éditeur."""
    from ..models.db_models import Metadata, PublisherProfile
    known = set((await db.execute(select(PublisherProfile.name_key))).scalars().all())
    rows = (await db.execute(select(Metadata.Publisher).distinct().where(Metadata.Publisher.isnot(None)))).scalars().all()
    out: dict[str, str] = {}
    for field in rows:
        for n in (field or "").split(","):
            n = n.strip()
            k = psvc.name_key(n)
            if k and k not in known and k not in out:
                out[k] = n
    return sorted(out.values(), key=str.lower)


async def _fetch_all(db, names, lookup, save, label: str) -> dict:
    stats = {"found": 0, "not_found": 0, "stopped": False}
    if not names:
        return stats
    log.info("Fiches %s : %d à récupérer", label, len(names))
    for name in names:
        try:
            data = await lookup(name)
        except ServiceError as e:
            log.warning("Fiches %s : arrêt (%s), reprise au prochain déclenchement", label, e.message)
            stats["stopped"] = True
            break
        except Exception:  # article mal formé, etc. : on passe au suivant
            log.exception("Fiche %s « %s » ignorée", label, name)
            continue
        await save(db, name, data)
        stats["found" if data.get("status") == "found" else "not_found"] += 1
    return stats


async def fetch_missing() -> dict:
    """Un passage complet. Renvoie {"found", "not_found", "stopped"}."""
    from ..database import AsyncSessionLocal
    from .activity import log as activity_log
    async with AsyncSessionLocal() as db:
        stats = await _fetch_all(db, await missing_authors(db), svc.lookup, svc.save_lookup, "auteur")
        pub = {"found": 0, "not_found": 0, "stopped": stats["stopped"]}
        if not stats["stopped"]:
            pub = await _fetch_all(db, await missing_publishers(db), psvc.lookup, psvc.save_lookup, "éditeur")
        stats["publishers"] = pub
        parts = []
        if stats["found"] or stats["not_found"]:
            parts.append(f"auteurs : {stats['found']} trouvées, {stats['not_found']} sans fiche")
        if pub["found"] or pub["not_found"]:
            parts.append(f"éditeurs : {pub['found']} trouvées, {pub['not_found']} sans fiche")
        stopped = stats["stopped"] or pub["stopped"]
        if parts or stopped:
            msg = "Fiches récupérées, " + " ; ".join(parts) if parts else "Fiches non récupérées"
            if stopped:
                msg += " (interrompu : Wikipédia ne répond pas, reprise au prochain scan)"
            await activity_log(db, "author_profiles", msg, status="error" if stopped else "ok")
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
