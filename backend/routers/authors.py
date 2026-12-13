"""Fiches auteur (photo, dates, biographie) — issue #32. Récupérées à la première
consultation puis gardées en base ; « Actualiser » et « Éditer la fiche » (issue #34)
réservés à qui peut éditer les métadonnées."""
import json
import re
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..clock import utcnow
from ..config import settings
from ..database import get_db
from ..dependencies import get_current_user, require_permission
from ..models.db_models import AuthorProfile, BedethequeAuthorLink, Metadata, Tome, User
from ..services import author_profiles as svc
from ..services.hidden_series import get_user_excluded_series_ids
from ..services.http_client import ServiceError

router = APIRouter(prefix="/api/authors", tags=["authors"])

_FIELDS = svc.PROFILE_FIELDS


class AuthorProfileOut(BaseModel):
    name: str
    status: str  # "found" | "not_found" | "unavailable" (Wikimédia injoignable, rien d'enregistré)
    source: str | None = None
    source_url: str | None = None
    description: str | None = None
    bio: str | None = None
    birth_date: str | None = None
    death_date: str | None = None
    birth_place: str | None = None
    country: str | None = None
    native_name: str | None = None
    gender: str | None = None
    wikidata_id: str | None = None
    photo_url: str | None = None
    photo_link: str | None = None
    photo_credit: str | None = None
    photo_source_url: str | None = None
    bedetheque_url: str | None = None
    wikipedia_url: str | None = None
    bibliography: list[dict] = []
    locked: bool = False


class AuthorNameIn(BaseModel):
    name: str


class AuthorPreviewIn(BaseModel):
    name: str
    url: str


class AuthorEditIn(BaseModel):
    """Fiche saisie à la main (« Éditer la fiche »). Les champs vides sont effacés."""
    name: str
    bio: str | None = None
    native_name: str | None = None
    birth_date: str | None = None
    death_date: str | None = None
    birth_place: str | None = None
    country: str | None = None
    photo_link: str | None = None
    wikipedia_url: str | None = None
    bedetheque_url: str | None = None
    # Repris tels quels (valeurs actuelles ou importées depuis Wikipédia) :
    description: str | None = None
    gender: str | None = None
    wikidata_id: str | None = None
    photo_credit: str | None = None
    photo_source_url: str | None = None


_DATE_RE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


def _out(p: AuthorProfile, link: str | None = None) -> AuthorProfileOut:
    try:
        biblio = json.loads(p.bibliography) if p.bibliography else []
    except ValueError:
        biblio = []
    return AuthorProfileOut(
        name=p.name, status=p.status, locked=p.locked, bedetheque_url=p.bedetheque_url or link,
        photo_url=f"/api/authors/photo/{p.id}?v={p.photo_version}" if p.photo_version else None,
        bibliography=biblio,
        **{f: getattr(p, f) for f in _FIELDS},
    )


async def _link(db: AsyncSession, name: str) -> str | None:
    """Lien Bedetheque relevé sur une fiche album ou série (issue #33)."""
    return (await db.execute(select(BedethequeAuthorLink.url)
                             .where(BedethequeAuthorLink.name_key == svc.name_key(name)))).scalar_one_or_none()


async def _assert_known_author(db: AsyncSession, user: User, name: str) -> None:
    """Seuls les auteurs présents dans la bibliothèque visible ont une fiche : pas de
    requêtes vers Wikimédia pour un nom quelconque."""
    key = svc.name_key(name)
    if not key:
        raise HTTPException(status_code=404, detail="Auteur introuvable")
    # Pas de préfiltre SQL : LIKE ne sait pas ignorer les accents (« Gérard » / « gerard »).
    q = (select(Metadata.Writer, Metadata.Penciller).distinct().join(Tome, Tome.id == Metadata.tome_id)
         .where(or_(Metadata.Writer.isnot(None), Metadata.Penciller.isnot(None))))
    excluded = await get_user_excluded_series_ids(db, user)
    if excluded:
        q = q.where(Tome.series_id.notin_(excluded))
    for writer, penciller in (await db.execute(q)).all():
        for field in (writer, penciller):
            if any(svc.name_key(n) == key for n in (field or "").split(",")):
                return
    raise HTTPException(status_code=404, detail="Auteur introuvable")


async def _get(db: AsyncSession, name: str) -> AuthorProfile | None:
    return (await db.execute(select(AuthorProfile).where(AuthorProfile.name_key == svc.name_key(name)))).scalar_one_or_none()


async def _apply(db: AsyncSession, name: str, data: dict, *, locked: bool | None = None) -> AuthorProfile:
    return await svc.save_lookup(db, name, data, locked=locked)


@router.get("/profile", response_model=AuthorProfileOut, dependencies=[Depends(require_permission("library.read"))])
async def get_profile(name: str = Query(...), db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    await _assert_known_author(db, current_user, name)
    p = await _get(db, name)
    link = await _link(db, name)
    if p is not None:
        return _out(p, link)
    if not settings.AUTHOR_ONLINE_LOOKUP:
        return AuthorProfileOut(name=name.strip(), status="not_found", bedetheque_url=link)
    try:
        data = await svc.lookup(name)
    except ServiceError:
        # Panne passagère : on n'enregistre rien, la prochaine visite réessaiera.
        return AuthorProfileOut(name=name.strip(), status="unavailable", bedetheque_url=link)
    return _out(await _apply(db, name, data), link)


@router.post("/profile/refresh", response_model=AuthorProfileOut, dependencies=[Depends(require_permission("library.metadata_edit"))])
async def refresh_profile(body: AuthorNameIn, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    await _assert_known_author(db, current_user, body.name)
    p = await _get(db, body.name)
    link = await _link(db, body.name)
    if p is not None and p.locked:
        # Fiche éditée : on ne relit que les liens choisis à la main.
        if not (p.wikipedia_url or p.bedetheque_url):
            return _out(p, link)
        wiki = await svc.lookup(body.name, url=p.wikipedia_url) if p.wikipedia_url else {}
        data = await svc.lookup_with_bedetheque(body.name, p.bedetheque_url, wiki=wiki) if p.bedetheque_url else wiki
    else:
        bdt_url = (p.bedetheque_url if p else None) or link
        # ServiceError → 503 (gestionnaire global), rien de modifié.
        data = await (svc.lookup_with_bedetheque(body.name, bdt_url) if bdt_url else svc.lookup(body.name))
    return _out(await _apply(db, body.name, data), link)


@router.post("/profile/preview", dependencies=[Depends(require_permission("library.metadata_edit"))])
async def preview_profile(body: AuthorPreviewIn, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Lit un article Wikipédia ou une page auteur Bedetheque pour pré-remplir « Éditer la
    fiche », sans rien enregistrer."""
    await _assert_known_author(db, current_user, body.name)
    try:
        if svc.is_bedetheque_author_url(body.url):
            return await svc.fetch_bedetheque_author(body.url)  # issue #41
        data = await svc.lookup(body.name, url=body.url, with_photo=False)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    data.pop("photo", None)
    return data


def _clean(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


@router.put("/profile", response_model=AuthorProfileOut, dependencies=[Depends(require_permission("library.metadata_edit"))])
async def edit_profile(body: AuthorEditIn, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    await _assert_known_author(db, current_user, body.name)
    f = {k: _clean(v) if isinstance(v, str) else v for k, v in body.model_dump().items()}
    for key, label in (("birth_date", "naissance"), ("death_date", "décès")):
        if f[key] and not _DATE_RE.match(f[key]):
            raise HTTPException(status_code=400, detail=f"Date de {label} invalide (AAAA, AAAA-MM ou AAAA-MM-JJ)")
    if f["wikipedia_url"]:
        try:
            svc.parse_wikipedia_url(f["wikipedia_url"])
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    if f["bedetheque_url"]:
        host = urlparse(f["bedetheque_url"]).hostname or ""
        if not host.endswith("bedetheque.com"):
            raise HTTPException(status_code=400, detail="Le lien Bedetheque doit mener à bedetheque.com")

    p = await _get(db, body.name)
    # Photo téléchargée avant toute écriture : un lien invalide ou un site muet ne modifie rien.
    keep_photo = bool(p and p.photo_version and p.photo_link == f["photo_link"] and svc.photo_path(p.id).exists())
    photo = None
    if f["photo_link"] and not keep_photo:
        try:
            photo = await svc.download_photo(f["photo_link"])
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except ServiceError as e:
            if e.kind != "not_found":
                raise
            raise HTTPException(status_code=400, detail="Image introuvable à cette adresse")

    if p is None:
        p = AuthorProfile(name_key=svc.name_key(body.name), name=body.name.strip(), photo_version=0, locked=False)
        db.add(p)
        await db.flush()
    p.name = body.name.strip()
    for key in ("bio", "native_name", "birth_date", "death_date", "birth_place", "country", "photo_link",
                "bedetheque_url", "description", "gender", "wikidata_id"):
        setattr(p, key, f[key])
    p.photo_credit, p.photo_source_url = (f["photo_credit"], f["photo_source_url"]) if f["photo_link"] else (None, None)
    p.wikipedia_url = f["wikipedia_url"]
    p.source, p.source_url = (("bedetheque", f["bedetheque_url"]) if f["bedetheque_url"]
                              else ("wikipedia", f["wikipedia_url"]) if f["wikipedia_url"] else (None, None))
    path = svc.photo_path(p.id)
    if photo is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(photo)
        p.photo_version = (p.photo_version or 0) + 1
    elif not f["photo_link"]:
        path.unlink(missing_ok=True)
        p.photo_version = 0
    has_content = any(f[k] for k in ("bio", "native_name", "birth_date", "death_date", "birth_place", "country",
                                     "photo_link", "wikipedia_url", "bedetheque_url"))
    p.status = "found" if has_content else "not_found"
    p.locked = True
    p.fetched_at = utcnow()
    await db.commit()
    await db.refresh(p)
    return _out(p)


@router.post("/sync", dependencies=[Depends(require_permission("library.metadata_edit"))])
async def start_sync():
    """« Mettre à jour les auteurs et éditeurs » (menu Scanner, issue #44)."""
    from ..services import author_sync
    if not settings.AUTHOR_ONLINE_LOOKUP:
        raise HTTPException(status_code=409, detail="La recherche en ligne des fiches est désactivée")
    author_sync.start_manual()
    return author_sync.progress


@router.get("/sync", dependencies=[Depends(require_permission("library.metadata_edit"))])
async def sync_status():
    from ..services import author_sync
    return {**author_sync.progress, "status": "running" if author_sync.running() else author_sync.progress["status"]}


@router.get("/photos", dependencies=[Depends(require_permission("library.read"))])
async def list_photos(db: AsyncSession = Depends(get_db)):
    """Photos connues, pour la page Auteurs et la recherche : [{name_key, photo_url}]."""
    rows = (await db.execute(select(AuthorProfile.id, AuthorProfile.name_key, AuthorProfile.photo_version)
                             .where(AuthorProfile.photo_version > 0))).all()
    return [{"name_key": k, "photo_url": f"/api/authors/photo/{i}?v={v}"} for i, k, v in rows]


@router.get("/photo/{profile_id}", dependencies=[Depends(require_permission("library.read"))])
async def get_photo(profile_id: int):
    path = svc.photo_path(profile_id)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Aucune photo")
    return FileResponse(str(path), media_type="image/jpeg", headers={"Cache-Control": "public, max-age=604800, must-revalidate"})
