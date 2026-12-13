"""Fiches auteur depuis Wikipédia / Wikidata / Wikimedia Commons (issue #32).

- **Wikipédia** (API REST « summary ») : premier paragraphe, ligne de description, photo,
  identifiant Wikidata. Recherche par nom via l'API de recherche ; un résultat n'est retenu que
  si son titre contient tous les mots du nom ET que sa description parle de bande dessinée
  (homonymes fréquents : « Morris », « Hermann »…).
- **Wikidata** : dates exactes de naissance/décès, lieu de naissance, nationalité, nom
  d'origine (鳥山 明), genre (accord « Né »/« Née »).
- **Commons** : photo réduite à 500 px et crédit (auteur, licence) — obligatoire pour la
  réutiliser. Seules les images de Commons (licence libre) sont reprises, jamais celles
  hébergées localement sur Wikipédia (souvent en « fair use »).

Toutes les requêtes passent par http_client.WIKIMEDIA (rythme, reprises, erreurs typées).
"""
from __future__ import annotations

import html
import io
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from PIL import Image

from ..clock import utcnow
from ..config import settings
from .http_client import IMAGES, WIKIMEDIA, ServiceError

PHOTO_DIR = Path(settings.COVER_CACHE_DIR).parent / "author_photos"
PHOTO_MAX = 500

_COMICS_WORDS = (
    "bande dessinee", "bandes dessinees", "dessinateur", "dessinatrice", "scenariste",
    "mangaka", "manga", "comics", "illustrateur", "illustratrice", "coloriste", "bedeiste",
    "auteur de bd", "autrice de bd", "caricaturiste", "cartoonist",
)


def name_key(name: str) -> str:
    """Clé de rattachement d'une fiche à un nom : casse, accents et espaces ignorés (même
    règle que la fusion d'auteurs, routers/library.py::_fold_name)."""
    s = unicodedata.normalize("NFD", name or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(s.lower().split())


def _words(s: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9]+", name_key(s)) if len(w) > 1]


# Pour un article dont le titre contient d'autres mots que le nom (« William Morris » pour
# « Morris ») : il faut une mention explicite de la BD, « illustrateur » ne suffit pas.
_STRONG_COMICS_WORDS = ("bande dessinee", "bandes dessinees", "mangaka", "manga", "comics", "bedeiste", "auteur de bd", "autrice de bd")


def looks_like_comics(summary: dict, strict: bool = False) -> bool:
    text = name_key(f"{summary.get('description') or ''} {(summary.get('extract') or '')[:400]}")
    return any(w in text for w in (_STRONG_COMICS_WORDS if strict else _COMICS_WORDS))


def title_match(name: str, title: str) -> str | None:
    """Rapport entre le nom et le titre d'un article (hors précision entre parenthèses) :
    "exact" (mêmes mots, dans n'importe quel ordre : « Toriyama Akira » ↔ « Akira Toriyama »,
    « Hermann » ↔ « Hermann (auteur) »), "partial" (le titre contient tous les mots du nom et
    d'autres : « Franquin » ↔ « André Franquin »), sinon None."""
    base = re.sub(r"\s*\(.*?\)\s*", " ", title or "")
    title_words = set(_words(base))
    wanted = set(_words(name))
    if not wanted or not wanted <= title_words:
        return None
    return "exact" if wanted == title_words else "partial"


def title_matches(name: str, title: str) -> bool:
    return title_match(name, title) is not None


def parse_wikipedia_url(url: str) -> tuple[str, str]:
    """(hôte, titre) d'une adresse d'article Wikipédia. ValueError sinon."""
    u = urlparse((url or "").strip())
    host = (u.hostname or "").lower()
    if u.scheme not in ("http", "https") or not re.fullmatch(r"[a-z\-]+(\.m)?\.wikipedia\.org", host):
        raise ValueError("Adresse Wikipédia attendue (ex. https://fr.wikipedia.org/wiki/Akira_Toriyama)")
    if not u.path.startswith("/wiki/") or len(u.path) <= len("/wiki/"):
        raise ValueError("Adresse d'article Wikipédia attendue (…/wiki/Nom)")
    return host.replace(".m.", "."), unquote(u.path[len("/wiki/"):])


async def _json(url: str, params: dict | None = None) -> dict:
    resp = await WIKIMEDIA.get(url, params=params)
    return resp.json()


async def fetch_summary(host: str, title: str) -> dict | None:
    try:
        data = await _json(f"https://{host}/api/rest_v1/page/summary/{quote(title.replace(' ', '_'), safe='')}")
    except ServiceError as e:
        if e.kind == "not_found":
            return None
        raise
    if data.get("type") == "disambiguation":
        return None
    return data


async def _search_titles(host: str, query: str) -> list[str]:
    data = await _json(f"https://{host}/w/api.php", {
        "action": "query", "list": "search", "srsearch": query, "srlimit": 8,
        "srnamespace": 0, "format": "json",
    })
    return [h.get("title") or "" for h in (data.get("query") or {}).get("search") or []]


async def search_summary(name: str, host: str = "fr.wikipedia.org") -> dict | None:
    """Meilleur article pour ce nom, ou None si rien de fiable. Titres identiques au nom
    d'abord, puis titres plus longs (avec un critère BD plus strict) ; si la recherche simple
    ne donne rien, seconde recherche « nom bande dessinée » (« Morris » → « Morris (dessinateur) »,
    absent des premiers résultats pour « Morris » seul)."""
    seen: set[str] = set()
    for query in (name, f"{name} bande dessinée"):
        titles = [t for t in await _search_titles(host, query) if t not in seen]
        seen.update(titles)
        ranked = [(t, title_match(name, t)) for t in titles]
        for wanted in ("exact", "partial"):
            for title, match in ranked:
                if match != wanted:
                    continue
                summary = await fetch_summary(host, title)
                if summary and looks_like_comics(summary, strict=(match == "partial")):
                    return summary
    return None


def _wd_value(claims: dict, prop: str):
    for claim in claims.get(prop) or []:
        if claim.get("rank") == "deprecated":
            continue
        value = (claim.get("mainsnak") or {}).get("datavalue", {}).get("value")
        if value is not None:
            return value
    return None


def _wd_date(value) -> str | None:
    """Date Wikidata → "AAAA-MM-JJ", "AAAA-MM" ou "AAAA" selon sa précision."""
    if not isinstance(value, dict) or not value.get("time"):
        return None
    m = re.match(r"\+?(-?\d{1,4})-(\d{2})-(\d{2})", value["time"])
    if not m:
        return None
    year, month, day = m.groups()
    precision = value.get("precision", 11)
    if int(year) <= 0:
        return None
    if precision >= 11 and day != "00":
        return f"{int(year):04d}-{month}-{day}"
    if precision == 10 and month != "00":
        return f"{int(year):04d}-{month}"
    return f"{int(year):04d}"


async def fetch_wikidata(qid: str) -> dict:
    data = await _json(f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json")
    entity = (data.get("entities") or {}).get(qid) or next(iter((data.get("entities") or {}).values()), {})
    claims = entity.get("claims") or {}
    out = {
        "birth_date": _wd_date(_wd_value(claims, "P569")),
        "death_date": _wd_date(_wd_value(claims, "P570")),
    }
    gender = (_wd_value(claims, "P21") or {}).get("id")
    out["gender"] = "f" if gender in ("Q6581072", "Q1052281") else "m" if gender in ("Q6581097", "Q2449503") else None
    native = _wd_value(claims, "P1559")
    if isinstance(native, dict) and native.get("text"):
        out["native_name"] = native["text"]
    place = (_wd_value(claims, "P19") or {}).get("id")
    country = (_wd_value(claims, "P27") or {}).get("id")
    ids = [i for i in (place, country) if i]
    if ids:
        labels = await _json("https://www.wikidata.org/w/api.php", {
            "action": "wbgetentities", "ids": "|".join(ids), "props": "labels",
            "languages": "fr|en", "format": "json",
        })
        ents = labels.get("entities") or {}

        def label(i):
            lab = (ents.get(i) or {}).get("labels") or {}
            return (lab.get("fr") or lab.get("en") or {}).get("value")

        out["birth_place"] = label(place) if place else None
        out["country"] = label(country) if country else None
    return out


def _commons_filename(image_url: str) -> str | None:
    """Nom du fichier Commons d'une URL upload.wikimedia.org (originale ou miniature)."""
    u = urlparse(image_url or "")
    if u.hostname != "upload.wikimedia.org":
        return None
    parts = u.path.split("/")
    if len(parts) < 5 or parts[1] != "wikipedia" or parts[2] != "commons":
        return None  # image locale d'un Wikipédia (souvent « fair use ») : pas reprise
    if parts[3] == "thumb":
        return unquote(parts[6]) if len(parts) > 6 else None
    return unquote(parts[5]) if len(parts) > 5 else None


def _strip_html(s: str | None) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())


async def fetch_photo_info(summary: dict) -> tuple[str, str, str] | None:
    """(adresse de l'image réduite, crédit, page du fichier) de la photo de l'article, ou None."""
    src = (summary.get("originalimage") or summary.get("thumbnail") or {}).get("source")
    filename = _commons_filename(src)
    if not filename:
        return None
    data = await _json("https://commons.wikimedia.org/w/api.php", {
        "action": "query", "titles": f"File:{filename}", "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": PHOTO_MAX, "format": "json",
    })
    pages = (data.get("query") or {}).get("pages") or {}
    info = next(iter(pages.values()), {}).get("imageinfo") or []
    if not info:
        return None
    info = info[0]
    meta = info.get("extmetadata") or {}
    artist = _strip_html((meta.get("Artist") or {}).get("value"))
    license_name = _strip_html((meta.get("LicenseShortName") or {}).get("value"))
    credit = ", ".join(p for p in (artist, license_name) if p) + " · Wikimedia Commons"
    img_url = info.get("thumburl") or info.get("url")
    if not img_url:
        return None
    return img_url, credit.strip(" ,·"), info.get("descriptionurl") or ""


PHOTO_MAX_BYTES = 15 * 1024 * 1024


async def download_photo(link: str) -> bytes:
    """Télécharge l'image à cette adresse et la réduit en JPEG (500 px). ValueError si
    l'adresse ou l'image ne conviennent pas ; ServiceError si le site ne répond pas."""
    parsed = urlparse((link or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Adresse d'image invalide")
    host = parsed.hostname or ""
    from .http_client import BEDETHEQUE
    client = (WIKIMEDIA if host.endswith(("wikimedia.org", "wikipedia.org"))
              else BEDETHEQUE if host.endswith("bedetheque.com") else IMAGES)
    resp = await client.get(link.strip())
    if len(resp.content) > PHOTO_MAX_BYTES:
        raise ValueError("Image trop lourde")
    try:
        return _to_jpeg(resp.content)
    except OSError:
        raise ValueError("Ce lien ne mène pas à une image")


def _to_jpeg(content: bytes) -> bytes:
    img = Image.open(io.BytesIO(content))
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    img.thumbnail((PHOTO_MAX, PHOTO_MAX), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    return out.getvalue()


def photo_path(profile_id: int) -> Path:
    return PHOTO_DIR / f"{profile_id}.jpg"


async def lookup(name: str, url: str | None = None, with_photo: bool = True) -> dict:
    """Fiche complète pour ce nom (ou cet article précis). Champs de AuthorProfile, plus
    `photo` (octets JPEG ou None ; pas téléchargée si with_photo=False, seul `photo_link`
    est rempli). {"status": "not_found"} si rien de fiable.
    Lève ServiceError si Wikimédia ne répond pas (rien ne doit alors être enregistré)."""
    if url:
        host, title = parse_wikipedia_url(url)
        summary = await fetch_summary(host, title)
        if summary is None:
            raise ValueError("Article Wikipédia introuvable")
    else:
        summary = await search_summary(name)
        if summary is None:
            return {"status": "not_found"}

    page_url = ((summary.get("content_urls") or {}).get("desktop") or {}).get("page")
    out = {
        "status": "found",
        "source": "wikipedia",
        "source_url": page_url,
        "wikipedia_url": page_url,
        "description": summary.get("description"),
        "bio": summary.get("extract"),
        "wikidata_id": summary.get("wikibase_item"),
        "birth_date": None, "death_date": None, "birth_place": None, "country": None,
        "native_name": None, "gender": None,
        "photo": None, "photo_link": None, "photo_credit": None, "photo_source_url": None,
    }
    if out["wikidata_id"]:
        out.update(await fetch_wikidata(out["wikidata_id"]))
    info = await fetch_photo_info(summary)
    if info:
        out["photo_link"], out["photo_credit"], out["photo_source_url"] = info
        if with_photo:
            try:
                out["photo"] = await download_photo(info[0])
            except (ServiceError, ValueError):
                # Le serveur d'images limite parfois les requêtes automatiques : fiche gardée
                # sans photo, « Actualiser » réessaiera.
                pass
    return out


PROFILE_FIELDS = ("source", "source_url", "wikidata_id", "description", "bio", "birth_date", "death_date",
                  "birth_place", "country", "native_name", "gender", "photo_link", "photo_credit", "photo_source_url",
                  "wikipedia_url")
# Gardés tels quels si le résultat ne les contient pas (une relecture de Wikipédia seule
# n'efface pas ce qui vient de Bedetheque).
_KEEP_IF_ABSENT = ("bedetheque_url", "bibliography")


async def save_lookup(db, name: str, data: dict, *, locked: bool | None = None):
    """Enregistre le résultat de lookup() pour ce nom (crée la fiche au besoin)."""
    from sqlalchemy import select

    from ..models.db_models import AuthorProfile
    p = (await db.execute(select(AuthorProfile).where(AuthorProfile.name_key == name_key(name)))).scalar_one_or_none()
    if p is None:
        p = AuthorProfile(name_key=name_key(name), name=name.strip(), photo_version=0, locked=False)
        db.add(p)
        await db.flush()
    p.name = name.strip()
    p.status = data.get("status", "not_found")
    for f in PROFILE_FIELDS:
        setattr(p, f, data.get(f))
    for f in _KEEP_IF_ABSENT:
        if f in data:
            v = data[f]
            setattr(p, f, json.dumps(v, ensure_ascii=False) if f == "bibliography" and v is not None else v)
    photo = data.get("photo")
    path = photo_path(p.id)
    if photo:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(photo)
        p.photo_version = (p.photo_version or 0) + 1
    else:
        path.unlink(missing_ok=True)
        p.photo_version = 0
    if locked is not None:
        p.locked = locked
    p.fetched_at = utcnow()
    await db.commit()
    await db.refresh(p)
    return p


# ── Page auteur Bedetheque (issue #41) ──
# Lue seulement à la demande (« Importer » dans « Éditer la fiche »), via http_client.BEDETHEQUE.
# Si le site oppose sa protection anti-robots, ServiceError("blocked") : pas de contournement.

_BDT_DATE = re.compile(r"(?:(\d{1,2})/)?(?:(\d{1,2})/)?(\d{4})")
_SMALL = {"de", "du", "des", "la", "le", "les", "et", "d", "l"}


def is_bedetheque_author_url(url: str) -> bool:
    u = urlparse((url or "").strip())
    return (u.scheme in ("http", "https") and (u.hostname or "").endswith("bedetheque.com")
            and u.path.startswith("/auteur-"))


def _bdt_date(text: str) -> str | None:
    """« le 05/04/1955 » → 1955-04-05, « 04/1955 » → 1955-04, « en 1955 » → 1955."""
    m = _BDT_DATE.search(text or "")
    if not m:
        return None
    a, b, year = m.groups()
    if a and b:
        return f"{year}-{int(b):02d}-{int(a):02d}"
    if a:
        return f"{year}-{int(a):02d}"
    return year


def _country_label(text: str) -> str | None:
    """« JAPON » → « Japon », « ÉTATS-UNIS » → « États-Unis »."""
    text = " ".join((text or "").split())
    if not text:
        return None
    parts = re.split(r"([\s\-'])", text.lower())
    out = [p if (p in _SMALL and i) or not p.strip(" -'") else p[:1].upper() + p[1:] for i, p in enumerate(parts)]
    return "".join(out)


def parse_bedetheque_author(page: str) -> dict:
    """Champs de fiche lus sur une page auteur Bedetheque (vides s'ils n'y sont pas)."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(page, "html.parser")
    out: dict = {"birth_date": None, "death_date": None, "country": None, "bio": None, "photo_link": None}
    img = soup.select_one(".bdt-auh-photo img")
    if img and img.get("src", "").startswith("http"):
        out["photo_link"] = img["src"]
    for dt in soup.select(".bdt-auh-facts dt"):
        label = name_key(dt.get_text())
        dd = dt.find_next_sibling("dd")
        if dd is None:
            continue
        if label == "naissance":
            country = dd.select_one(".bdt-country")
            if country:
                out["country"] = _country_label(country.get_text())
                country.extract()
            out["birth_date"] = _bdt_date(dd.get_text())
        elif label == "deces":
            out["death_date"] = _bdt_date(dd.get_text())
    paras = [" ".join(p.get_text(" ").split()) for p in soup.select(".bdt-auteur-bio .bdt-bio p")]
    paras = [p for p in paras if p and not p.startswith("Texte ©")]
    if paras:
        out["bio"] = "\n\n".join(paras)
    return out


def parse_bedetheque_bibliography(page: str) -> list[dict]:
    """Séries principales de l'auteur (tableau « Séries principales », éditions françaises,
    sans les déclinaisons repliées sous une série) : [{"name", "url", "from", "to"}]."""
    from bs4 import BeautifulSoup

    from .scraper_bedetheque import _reorder_article
    soup = BeautifulSoup(page, "html.parser")
    out: list[dict] = []
    for table in soup.select("table.bdt-biblio"):
        caption = table.find("caption")
        if caption is None or not name_key(caption.get_text(" ")).startswith("series principales"):
            continue
        for tr in table.select("tr[data-nom]"):
            if "bdt-biblio-enfant" in (tr.get("class") or []) or tr.get("data-langue") != "fr":
                continue
            a = tr.select_one(".bdt-biblio-titre a[href]")
            if a is None:
                continue
            years = [" ".join(td.get_text().split()) or None for td in tr.select("td.n")]
            out.append({
                "name": _reorder_article(" ".join(a.get_text(" ").split())),
                "url": a["href"].strip(),
                "from": years[0] if years else None,
                "to": years[1] if len(years) > 1 else None,
            })
    return out


async def fetch_bedetheque_author(url: str) -> dict:
    """Fiche depuis la page auteur Bedetheque. ValueError si l'adresse n'en est pas une,
    ServiceError si le site ne répond pas ou bloque les requêtes automatiques."""
    from .http_client import BEDETHEQUE
    if not is_bedetheque_author_url(url):
        raise ValueError("Adresse de page auteur Bedetheque attendue (https://www.bedetheque.com/auteur-…)")
    resp = await BEDETHEQUE.get(url.strip())
    data = parse_bedetheque_author(resp.text)
    data["bedetheque_url"] = url.strip()
    data["bibliography"] = parse_bedetheque_bibliography(resp.text)
    return data


def profile_as_lookup(p) -> dict | None:
    """Fiche en base au format de lookup() (photo comprise), pour la compléter sans
    réinterroger Wikipédia. None si elle ne vient pas de Wikipédia."""
    if p is None or p.status != "found" or p.source != "wikipedia" or not p.wikipedia_url:
        return None
    out = {k: getattr(p, k) for k in PROFILE_FIELDS}
    out["status"] = "found"
    path = photo_path(p.id)
    out["photo"] = path.read_bytes() if p.photo_version and path.exists() else None
    if out["photo"] is None:
        out["photo_link"] = None
    return out


# ── Fiche Bedetheque d'abord, Wikipédia en complément (issue #33) ──
_MERGED = ("bio", "birth_date", "death_date", "birth_place", "country", "native_name", "photo_link")


async def lookup_with_bedetheque(name: str, bdt_url: str, wiki: dict | None = None) -> dict:
    """Fiche depuis la page auteur Bedetheque (lien relevé sur une fiche album ou série),
    complétée par Wikipédia : chaque champ prend la valeur de Bedetheque si elle existe.
    `wiki` : résultat Wikipédia déjà connu (fiche en base) ; sinon Wikipédia est interrogé.
    Lève ServiceError si Bedetheque ne répond pas ou bloque (rien ne doit être enregistré) ;
    une panne de Wikipédia seule donne une fiche Bedetheque sans complément."""
    bdt = await fetch_bedetheque_author(bdt_url)
    if wiki is None:
        try:
            wiki = await lookup(name)
        except ServiceError:
            wiki = {}
    if wiki.get("status") != "found":
        wiki = {}
    out = {k: wiki.get(k) for k in PROFILE_FIELDS}
    out["photo"] = wiki.get("photo")
    for k in _MERGED:
        if bdt.get(k):
            out[k] = bdt[k]
    if bdt.get("photo_link") and bdt["photo_link"] != wiki.get("photo_link"):
        try:
            out["photo"] = await download_photo(bdt["photo_link"])
            out["photo_credit"], out["photo_source_url"] = None, None
        except (ServiceError, ValueError):
            # Photo Bedetheque inaccessible : celle de Wikipédia (s'il y en a une) reste.
            out["photo_link"] = wiki.get("photo_link")
    found = any(out.get(k) for k in _MERGED) or bool(bdt.get("bibliography")) or bool(wiki)
    out.update({
        "status": "found" if found else "not_found", "source": "bedetheque", "source_url": bdt_url,
        "bedetheque_url": bdt_url, "bibliography": bdt.get("bibliography") or [],
    })
    return out
