"""Fiches éditeur (logo, site web, description) — issue #36, sur le modèle des fiches auteur
(routers/authors.py) : récupérées en ligne (Wikipédia/Wikidata) ou saisies à la main."""
import re
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..clock import utcnow
from ..config import settings
from ..database import get_db
from ..dependencies import get_current_user, require_permission
from ..models.db_models import Metadata, PublisherProfile, Tome, User
from ..services import publisher_profiles as svc
from ..services.hidden_series import get_user_excluded_series_ids
from ..services.http_client import ServiceError

router = APIRouter(prefix="/api/publishers", tags=["publishers"])

_DATE_RE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


class PublisherProfileOut(BaseModel):
    name: str
    status: str  # "found" | "not_found" | "unavailable"
    source: str | None = None
    source_url: str | None = None
    wikidata_id: str | None = None
    description: str | None = None
    bio: str | None = None
    website: str | None = None
    founded: str | None = None
    country: str | None = None
    logo_url: str | None = None
    logo_link: str | None = None
    locked: bool = False


class NameIn(BaseModel):
    name: str


class PreviewIn(BaseModel):
    name: str
    url: str


class EditIn(BaseModel):
    name: str
    bio: str | None = None
    website: str | None = None
    founded: str | None = None
    country: str | None = None
    logo_link: str | None = None
    wikipedia_url: str | None = None
    description: str | None = None
    wikidata_id: str | None = None


def _out(p: PublisherProfile) -> PublisherProfileOut:
    return PublisherProfileOut(
        name=p.name, status=p.status, locked=p.locked,
        logo_url=f"/api/publishers/logo/{p.id}?v={p.logo_version}" if p.logo_version else None,
        **{f: getattr(p, f) for f in svc.PROFILE_FIELDS},
    )


async def _assert_known(db: AsyncSession, user: User, name: str) -> None:
    """Seuls les éditeurs présents dans la bibliothèque visible ont une fiche."""
    key = svc.name_key(name)
    if not key:
        raise HTTPException(status_code=404, detail="Éditeur introuvable")
    q = (select(Metadata.Publisher).distinct().join(Tome, Tome.id == Metadata.tome_id)
         .where(Metadata.Publisher.isnot(None)))
    excluded = await get_user_excluded_series_ids(db, user)
    if excluded:
        q = q.where(Tome.series_id.notin_(excluded))
    for (field,) in (await db.execute(q)).all():
        if any(svc.name_key(n) == key for n in (field or "").split(",")):
            return
    raise HTTPException(status_code=404, detail="Éditeur introuvable")


async def _get(db: AsyncSession, name: str) -> PublisherProfile | None:
    return (await db.execute(select(PublisherProfile).where(PublisherProfile.name_key == svc.name_key(name)))).scalar_one_or_none()


@router.get("/profile", response_model=PublisherProfileOut, dependencies=[Depends(require_permission("library.read"))])
async def get_profile(name: str = Query(...), db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    await _assert_known(db, current_user, name)
    p = await _get(db, name)
    if p is not None:
        return _out(p)
    if not settings.AUTHOR_ONLINE_LOOKUP:
        return PublisherProfileOut(name=name.strip(), status="not_found")
    try:
        data = await svc.lookup(name)
    except ServiceError:
        return PublisherProfileOut(name=name.strip(), status="unavailable")  # rien d'enregistré
    return _out(await svc.save_lookup(db, name, data))


@router.post("/profile/refresh", response_model=PublisherProfileOut, dependencies=[Depends(require_permission("library.metadata_edit"))])
async def refresh_profile(body: NameIn, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    await _assert_known(db, current_user, body.name)
    p = await _get(db, body.name)
    if p is not None and p.locked:
        if not p.source_url:
            return _out(p)
        data = await svc.lookup(body.name, url=p.source_url)
    else:
        data = await svc.lookup(body.name)  # ServiceError → 503, rien de modifié
    return _out(await svc.save_lookup(db, body.name, data))


@router.post("/profile/preview", dependencies=[Depends(require_permission("library.metadata_edit"))])
async def preview_profile(body: PreviewIn, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    await _assert_known(db, current_user, body.name)
    try:
        data = await svc.lookup(body.name, url=body.url, with_logo=False)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    data.pop("logo", None)
    return data


def _clean(v):
    if not isinstance(v, str):
        return v
    v = v.strip()
    return v or None


@router.put("/profile", response_model=PublisherProfileOut, dependencies=[Depends(require_permission("library.metadata_edit"))])
async def edit_profile(body: EditIn, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    await _assert_known(db, current_user, body.name)
    f = {k: _clean(v) for k, v in body.model_dump().items()}
    if f["founded"] and not _DATE_RE.match(f["founded"]):
        raise HTTPException(status_code=400, detail="Date de fondation invalide (AAAA, AAAA-MM ou AAAA-MM-JJ)")
    if f["wikipedia_url"]:
        try:
            svc.parse_wikipedia_url(f["wikipedia_url"])
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    if f["website"]:
        if "://" not in f["website"]:
            f["website"] = "https://" + f["website"]
        u = urlparse(f["website"])
        if u.scheme not in ("http", "https") or not u.netloc:
            raise HTTPException(status_code=400, detail="Adresse du site web invalide")

    p = await _get(db, body.name)
    keep_logo = bool(p and p.logo_version and p.logo_link == f["logo_link"] and svc.logo_path(p.id).exists())
    logo = None
    if f["logo_link"] and not keep_logo:
        try:
            logo = await svc.download_logo(f["logo_link"])  # avant toute écriture
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    if p is None:
        p = PublisherProfile(name_key=svc.name_key(body.name), name=body.name.strip(), logo_version=0, locked=False)
        db.add(p)
        await db.flush()
    p.name = body.name.strip()
    for key in ("bio", "website", "founded", "country", "logo_link", "description", "wikidata_id"):
        setattr(p, key, f[key])
    p.source_url = f["wikipedia_url"]
    p.source = "wikipedia" if f["wikipedia_url"] else None
    path = svc.logo_path(p.id)
    if logo is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(logo)
        p.logo_version = (p.logo_version or 0) + 1
    elif not f["logo_link"]:
        path.unlink(missing_ok=True)
        p.logo_version = 0
    has_content = any(f[k] for k in ("bio", "website", "founded", "country", "logo_link", "wikipedia_url"))
    p.status = "found" if has_content else "not_found"
    p.locked = True
    p.fetched_at = utcnow()
    await db.commit()
    await db.refresh(p)
    return _out(p)


@router.get("/logos", dependencies=[Depends(require_permission("library.read"))])
async def list_logos(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(PublisherProfile.id, PublisherProfile.name_key, PublisherProfile.logo_version)
                             .where(PublisherProfile.logo_version > 0))).all()
    return [{"name_key": k, "logo_url": f"/api/publishers/logo/{i}?v={v}"} for i, k, v in rows]


@router.get("/logo/{profile_id}", dependencies=[Depends(require_permission("library.read"))])
async def get_logo(profile_id: int):
    path = svc.logo_path(profile_id)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Aucun logo")
    return FileResponse(str(path), media_type="image/png", headers={"Cache-Control": "public, max-age=604800, must-revalidate"})
