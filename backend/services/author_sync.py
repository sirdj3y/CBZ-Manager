"""Récupération en tâche de fond des fiches auteur (issue #35) et éditeur (issue #36) manquantes.

Déclenchée au démarrage, à la fin d'un scan et dès qu'un album est ajouté ou ses métadonnées
réécrites (nouvel auteur possible) : `request()` programme un passage 30 s plus tard (les
appels rapprochés, un par fichier pendant un scan, n'en font qu'un). Le passage cherche les
noms de Writer/Penciller sans fiche et les récupère un par un via author_profiles.lookup
(http_client.WIKIMEDIA, rythme 0,5 s). Si Wikimédia ne répond pas, il s'arrête sans rien
enregistrer pour l'auteur en cours ; le prochain déclenchement reprendra là.

Bedetheque d'abord (issue #33) : les liens vers les pages auteur relevés sur les fiches album
et série (scraper_bedetheque.remember_author_links) sont enregistrés, puis chaque auteur de la
bibliothèque qui a un lien est lu sur Bedetheque (une fois ; à nouveau si le lien change) et
complété par Wikipédia. Les fiches éditées à la main ne sont pas touchées. Si Bedetheque
bloque ou ne répond pas, on n'insiste pas : Wikipédia reste la source, reprise plus tard.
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


async def _library_authors(db) -> dict[str, str]:
    """{name_key: nom} des Writer/Penciller de la bibliothèque."""
    from ..models.db_models import Metadata
    rows = (await db.execute(select(Metadata.Writer, Metadata.Penciller).distinct()
                             .where(or_(Metadata.Writer.isnot(None), Metadata.Penciller.isnot(None))))).all()
    out: dict[str, str] = {}
    for row in rows:
        for field in row:
            for n in (field or "").split(","):
                n = n.strip()
                k = svc.name_key(n)
                if k and k not in out:
                    out[k] = n
    return out


async def save_links(db, links) -> int:
    """Enregistre des liens [(nom, url)] ; un lien qui change sera relu. Renvoie le nombre
    de liens nouveaux ou modifiés."""
    from ..clock import utcnow
    from ..models.db_models import BedethequeAuthorLink
    changed = 0
    for name, url in links:
        key = svc.name_key(name)
        if not key:
            continue
        row = (await db.execute(select(BedethequeAuthorLink).where(BedethequeAuthorLink.name_key == key))).scalar_one_or_none()
        if row is None:
            db.add(BedethequeAuthorLink(name_key=key, name=name, url=url, seen_at=utcnow()))
            changed += 1
            continue
        row.seen_at = utcnow()
        if row.url != url:
            row.url, row.fetched_at = url, None
            changed += 1
    await db.commit()
    return changed


async def bedetheque_pending(db) -> list[tuple[str, str]]:
    """[(nom, lien)] des auteurs de la bibliothèque dont la page Bedetheque reste à lire."""
    from ..models.db_models import AuthorProfile, BedethequeAuthorLink
    library = await _library_authors(db)
    locked = set((await db.execute(select(AuthorProfile.name_key).where(AuthorProfile.locked.is_(True)))).scalars().all())
    links = (await db.execute(select(BedethequeAuthorLink).where(BedethequeAuthorLink.fetched_at.is_(None)))).scalars().all()
    out = [(library[l.name_key], l.url) for l in links if l.name_key in library and l.name_key not in locked]
    return sorted(out, key=lambda t: t[0].lower())


async def fetch_bedetheque(db, pending) -> dict:
    from ..clock import utcnow
    from ..models.db_models import AuthorProfile, BedethequeAuthorLink
    stats = {"found": 0, "stopped": False}
    if not pending:
        return stats
    log.info("Fiches auteur Bedetheque : %d à lire", len(pending))
    for name, url in pending:
        key = svc.name_key(name)
        p = (await db.execute(select(AuthorProfile).where(AuthorProfile.name_key == key))).scalar_one_or_none()
        link = (await db.execute(select(BedethequeAuthorLink).where(BedethequeAuthorLink.name_key == key))).scalar_one()
        try:
            data = await svc.lookup_with_bedetheque(name, url, wiki=svc.profile_as_lookup(p))
        except ServiceError as e:
            if e.kind == "not_found":  # page disparue : on n'y revient pas
                link.fetched_at = utcnow()
                await db.commit()
                continue
            log.warning("Fiches auteur Bedetheque : arrêt (%s), reprise au prochain déclenchement", e.message)
            stats["stopped"] = True
            break
        except Exception:
            log.exception("Fiche Bedetheque « %s » ignorée", name)
            continue
        await svc.save_lookup(db, name, data)
        link.fetched_at = utcnow()
        await db.commit()
        stats["found"] += 1
    return stats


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
    from . import scraper_bedetheque as bd
    async with AsyncSessionLocal() as db:
        await save_links(db, bd.take_pending_links())
        bdt = await fetch_bedetheque(db, await bedetheque_pending(db))
        stats = await _fetch_all(db, await missing_authors(db), svc.lookup, svc.save_lookup, "auteur")
        stats["bedetheque"] = bdt
        pub = {"found": 0, "not_found": 0, "stopped": stats["stopped"]}
        if not stats["stopped"]:
            pub = await _fetch_all(db, await missing_publishers(db), psvc.lookup, psvc.save_lookup, "éditeur")
        stats["publishers"] = pub
        parts = []
        if bdt["found"]:
            parts.append(f"Bedetheque : {bdt['found']} fiches auteur")
        if stats["found"] or stats["not_found"]:
            parts.append(f"auteurs : {stats['found']} trouvées, {stats['not_found']} sans fiche")
        if pub["found"] or pub["not_found"]:
            parts.append(f"éditeurs : {pub['found']} trouvées, {pub['not_found']} sans fiche")
        stopped = stats["stopped"] or pub["stopped"]
        if parts or stopped or bdt["stopped"]:
            msg = "Fiches récupérées, " + " ; ".join(parts) if parts else "Fiches non récupérées"
            if bdt["stopped"]:
                msg += " (Bedetheque ne répond pas ou bloque les requêtes automatiques : Wikipédia seul, reprise plus tard)"
            if stopped:
                msg += " (interrompu : Wikipédia ne répond pas, reprise au prochain scan)"
            await activity_log(db, "author_profiles", msg, status="error" if stopped or bdt["stopped"] else "ok")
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
