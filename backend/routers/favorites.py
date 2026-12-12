"""Favoris personnels (séries et albums), propres à chaque compte — alimentent la section
"Favoris" du menu de gauche, les cœurs des cartes et fiches, le filtre "Favoris" des pages
Séries/Albums et le champ "favori" des smart lists."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..dependencies import get_current_user, require_permission
from ..models.db_models import Series, Tome, User, UserFavorite
from ..services.hidden_series import assert_series_visible, assert_tomes_visible, get_user_excluded_series_ids

router = APIRouter(prefix="/api/favorites", tags=["favorites"], dependencies=[Depends(require_permission("library.read"))])


class FavoritesOut(BaseModel):
    series_ids: list[int]  # dans l'ordre choisi par l'utilisateur
    tome_ids: list[int]


class FavoriteOrderIn(BaseModel):
    series_ids: list[int]


@router.get("", response_model=FavoritesOut)
async def list_favorites(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = (await db.execute(
        select(UserFavorite.series_id, UserFavorite.tome_id, Tome.series_id)
        .outerjoin(Tome, Tome.id == UserFavorite.tome_id)
        .where(UserFavorite.user_id == current_user.id)
        .order_by(UserFavorite.sort_order, UserFavorite.id)
    )).all()
    # Une série devenue invisible (masquée, public restreint) garde son favori en base, mais
    # n'est plus renvoyée : il réapparaît tel quel si la série redevient visible.
    excluded = await get_user_excluded_series_ids(db, current_user)
    series_ids = [sid for sid, tid, _ in rows if sid is not None and sid not in excluded]
    tome_ids = [tid for sid, tid, tsid in rows if tid is not None and tsid not in excluded]
    return FavoritesOut(series_ids=series_ids, tome_ids=tome_ids)


async def _existing(db: AsyncSession, user_id: int, *, series_id=None, tome_id=None):
    q = select(UserFavorite).where(UserFavorite.user_id == user_id)
    q = q.where(UserFavorite.series_id == series_id) if series_id is not None else q.where(UserFavorite.tome_id == tome_id)
    return (await db.execute(q)).scalar_one_or_none()


@router.put("/series/{series_id}")
async def add_series_favorite(series_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    if await db.get(Series, series_id) is None:
        raise HTTPException(status_code=404, detail="Série introuvable")
    await assert_series_visible(db, current_user, [series_id])
    if await _existing(db, current_user.id, series_id=series_id) is None:
        # Nouvelle série favorite : en fin de liste dans le menu.
        last = (await db.execute(
            select(func.max(UserFavorite.sort_order)).where(UserFavorite.user_id == current_user.id)
        )).scalar()
        db.add(UserFavorite(user_id=current_user.id, series_id=series_id, sort_order=(last or 0) + 1))
        await db.commit()
    return {"ok": True}


@router.delete("/series/{series_id}")
async def remove_series_favorite(series_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    fav = await _existing(db, current_user.id, series_id=series_id)
    if fav is not None:
        await db.delete(fav)
        await db.commit()
    return {"ok": True}


@router.put("/tomes/{tome_id}")
async def add_tome_favorite(tome_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    if await db.get(Tome, tome_id) is None:
        raise HTTPException(status_code=404, detail="Album introuvable")
    await assert_tomes_visible(db, current_user, [tome_id])
    if await _existing(db, current_user.id, tome_id=tome_id) is None:
        db.add(UserFavorite(user_id=current_user.id, tome_id=tome_id))
        await db.commit()
    return {"ok": True}


@router.delete("/tomes/{tome_id}")
async def remove_tome_favorite(tome_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    fav = await _existing(db, current_user.id, tome_id=tome_id)
    if fav is not None:
        await db.delete(fav)
        await db.commit()
    return {"ok": True}


@router.patch("/series/order")
async def reorder_series_favorites(body: FavoriteOrderIn, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    favs = (await db.execute(
        select(UserFavorite).where(UserFavorite.user_id == current_user.id, UserFavorite.series_id.isnot(None))
    )).scalars().all()
    by_series = {f.series_id: f for f in favs}
    position = {sid: i for i, sid in enumerate(body.series_ids)}
    # Les séries absentes de la liste reçue (ex. invisibles pour ce compte) gardent leur
    # place relative, après celles qui ont été réordonnées.
    tail = len(position)
    for f in sorted(favs, key=lambda f: (f.sort_order, f.id)):
        if f.series_id in position:
            f.sort_order = position[f.series_id]
        else:
            f.sort_order = tail
            tail += 1
    await db.commit()
    return {"ok": True, "series_ids": [sid for sid in body.series_ids if sid in by_series]}
