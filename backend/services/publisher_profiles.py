"""Fiches éditeur depuis Wikipédia / Wikidata / Commons (issue #36), sur le modèle des
fiches auteur (services/author_profiles.py, dont on reprend les briques).

- **Wikipédia** : premier paragraphe, description, identifiant Wikidata. Un article n'est
  retenu que s'il parle d'une maison d'édition, et pour un titre plus long que le nom
  (« Éditions Dupuis » pour « Dupuis »), seulement si les mots en plus sont du vocabulaire
  d'éditeur (éditions, groupe, comics…) : « Soleil » ne doit pas donner l'étoile.
- **Wikidata** : logo (P154, fichier Commons), site officiel (P856), fondation (P571), pays (P17).
- **Logo** : rendu PNG 400 px de Commons (les SVG sont convertis par Commons), transparence
  gardée. Seules les images de Commons sont reprises automatiquement.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image

from ..clock import utcnow
from ..config import settings
from . import author_profiles as ap
from .author_profiles import name_key, parse_wikipedia_url  # noqa: F401 (réexportés)
from .http_client import IMAGES, WIKIMEDIA, ServiceError

LOGO_DIR = Path(settings.COVER_CACHE_DIR).parent / "publisher_logos"
LOGO_MAX = 400

_STOP = {"le", "la", "les", "l", "du", "de", "des", "d", "et", "the", "of"}
# Mots qu'un titre d'article peut avoir en plus du nom de l'éditeur.
_EXTRA_OK = {"editions", "edition", "editeur", "groupe", "group", "publishing", "publications", "comics",
             "manga", "bd", "presse", "press", "media", "medias", "entertainment", "books", "livres",
             "productions", "production", "jeunesse", "france", "international", "sa", "sas", "inc"}
_PUBLISHER_WORDS = ("maison d'edition", "maison d edition", "editeur", "editrice", "groupe d'edition",
                    "groupe d edition", "label editorial", "publisher", "publishing", "imprint",
                    "edition de bande dessinee", "editions de bande dessinee", "societe d'edition",
                    "magazine de bande dessinee", "revue de bande dessinee", "magazine francais de bande dessinee",
                    "periodique de bande dessinee")

PROFILE_FIELDS = ("source", "source_url", "wikidata_id", "description", "bio", "website", "founded",
                  "country", "logo_link")


def _pwords(s: str) -> set[str]:
    return {w for w in re.split(r"[^a-z0-9]+", name_key(s)) if w and w not in _STOP}


def title_match(name: str, title: str) -> str | None:
    """"exact" (mêmes mots, hors articles et précision entre parenthèses), "partial" (le
    titre a en plus seulement des mots d'éditeur : « Éditions du Lombard » pour « Le
    Lombard »), sinon None."""
    base = re.sub(r"\s*\(.*?\)\s*", " ", title or "")
    t, n = _pwords(base), _pwords(name)
    if not n or not n <= t:
        return None
    if t == n:
        return "exact"
    return "partial" if (t - n) <= _EXTRA_OK else None


def looks_like_publisher(summary: dict) -> bool:
    text = name_key(f"{summary.get('description') or ''} {(summary.get('extract') or '')[:500]}")
    return any(w in text for w in _PUBLISHER_WORDS)


async def search_summary(name: str, host: str = "fr.wikipedia.org") -> dict | None:
    seen: set[str] = set()
    for query in (name, f"{name} maison d'édition", f"Éditions {name}"):
        titles = [t for t in await ap._search_titles(host, query) if t not in seen]
        seen.update(titles)
        ranked = [(t, title_match(name, t)) for t in titles]
        for wanted in ("exact", "partial"):
            for title, match in ranked:
                if match != wanted:
                    continue
                summary = await ap.fetch_summary(host, title)
                if summary and looks_like_publisher(summary):
                    return summary
    return None


async def fetch_wikidata(qid: str) -> dict:
    data = await ap._json(f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json")
    entity = (data.get("entities") or {}).get(qid) or next(iter((data.get("entities") or {}).values()), {})
    claims = entity.get("claims") or {}
    website = ap._wd_value(claims, "P856")
    logo = ap._wd_value(claims, "P154")
    out = {
        "website": website if isinstance(website, str) else None,
        "founded": ap._wd_date(ap._wd_value(claims, "P571")),
        "logo_file": logo if isinstance(logo, str) else None,
        "country": None,
    }
    country = (ap._wd_value(claims, "P17") or {}).get("id")
    if country:
        labels = await ap._json("https://www.wikidata.org/w/api.php", {
            "action": "wbgetentities", "ids": country, "props": "labels", "languages": "fr|en", "format": "json",
        })
        lab = ((labels.get("entities") or {}).get(country) or {}).get("labels") or {}
        out["country"] = (lab.get("fr") or lab.get("en") or {}).get("value")
    return out


async def commons_thumb(filename: str) -> str | None:
    data = await ap._json("https://commons.wikimedia.org/w/api.php", {
        "action": "query", "titles": f"File:{filename}", "prop": "imageinfo",
        "iiprop": "url", "iiurlwidth": LOGO_MAX, "format": "json",
    })
    pages = (data.get("query") or {}).get("pages") or {}
    info = next(iter(pages.values()), {}).get("imageinfo") or []
    return (info[0].get("thumburl") or info[0].get("url")) if info else None


def _to_png(content: bytes) -> bytes:
    img = Image.open(io.BytesIO(content))
    img = img.convert("RGBA") if img.mode not in ("RGB", "RGBA", "L", "LA") else img
    img.thumbnail((LOGO_MAX, LOGO_MAX), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()


async def download_logo(link: str) -> bytes:
    """Comme author_profiles.download_photo, mais en PNG (transparence des logos)."""
    from urllib.parse import urlparse
    parsed = urlparse((link or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Adresse d'image invalide")
    host = parsed.hostname or ""
    client = WIKIMEDIA if host.endswith(("wikimedia.org", "wikipedia.org")) else IMAGES
    resp = await client.get(link.strip())
    if len(resp.content) > ap.PHOTO_MAX_BYTES:
        raise ValueError("Image trop lourde")
    try:
        return _to_png(resp.content)
    except OSError:
        raise ValueError("Ce lien ne mène pas à une image (les SVG ne sont pas acceptés)")


def logo_path(profile_id: int) -> Path:
    return LOGO_DIR / f"{profile_id}.png"


async def lookup(name: str, url: str | None = None, with_logo: bool = True) -> dict:
    """Fiche pour ce nom (ou cet article). Champs de PublisherProfile, plus `logo` (octets
    PNG ou None). {"status": "not_found"} si rien de fiable. ServiceError si Wikimédia ne
    répond pas (rien ne doit alors être enregistré)."""
    if url:
        host, title = parse_wikipedia_url(url)
        summary = await ap.fetch_summary(host, title)
        if summary is None:
            raise ValueError("Article Wikipédia introuvable")
    else:
        summary = await search_summary(name)
        if summary is None:
            return {"status": "not_found"}
    out = {
        "status": "found", "source": "wikipedia",
        "source_url": ((summary.get("content_urls") or {}).get("desktop") or {}).get("page"),
        "description": summary.get("description"), "bio": summary.get("extract"),
        "wikidata_id": summary.get("wikibase_item"),
        "website": None, "founded": None, "country": None, "logo": None, "logo_link": None,
    }
    logo_file = None
    if out["wikidata_id"]:
        wd = await fetch_wikidata(out["wikidata_id"])
        logo_file = wd.pop("logo_file", None)
        out.update(wd)
    if not logo_file:
        logo_file = ap._commons_filename((summary.get("originalimage") or summary.get("thumbnail") or {}).get("source"))
    if logo_file:
        out["logo_link"] = await commons_thumb(logo_file)
        if with_logo and out["logo_link"]:
            try:
                out["logo"] = await download_logo(out["logo_link"])
            except (ServiceError, ValueError):
                pass  # fiche gardée sans logo, « Actualiser » réessaiera
    return out


async def save_lookup(db, name: str, data: dict, *, locked: bool | None = None):
    from sqlalchemy import select

    from ..models.db_models import PublisherProfile
    p = (await db.execute(select(PublisherProfile).where(PublisherProfile.name_key == name_key(name)))).scalar_one_or_none()
    if p is None:
        p = PublisherProfile(name_key=name_key(name), name=name.strip(), logo_version=0, locked=False)
        db.add(p)
        await db.flush()
    p.name = name.strip()
    p.status = data.get("status", "not_found")
    for f in PROFILE_FIELDS:
        setattr(p, f, data.get(f))
    logo = data.get("logo")
    path = logo_path(p.id)
    if logo:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(logo)
        p.logo_version = (p.logo_version or 0) + 1
    else:
        path.unlink(missing_ok=True)
        p.logo_version = 0
    if locked is not None:
        p.locked = locked
    p.fetched_at = utcnow()
    await db.commit()
    await db.refresh(p)
    return p
