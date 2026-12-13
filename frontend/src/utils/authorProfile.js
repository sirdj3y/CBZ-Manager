// Fiche auteur (issue #31) : tout est calculé à partir des albums déjà chargés (store tomes),
// sans appel serveur dédié. Les champs Writer/Penciller des métadonnées peuvent contenir
// plusieurs noms séparés par des virgules ; la comparaison ignore casse et accents.
import { normalizeSearch } from './text'

export function splitNames(field) {
  return (field || '').split(',').map(s => s.trim()).filter(Boolean)
}

// Même clé que le serveur (services/author_profiles.py::name_key) : casse, accents et
// espaces ignorés. Sert à retrouver la photo d'un auteur (page Auteurs, recherche).
export function authorNameKey(name) {
  return (name || '').normalize('NFD').replace(/\p{Mn}/gu, '').toLowerCase().split(/\s+/).filter(Boolean).join(' ')
}

export function authorPath(name) {
  return `/authors/${encodeURIComponent(name)}`
}

export function buildAuthorProfile(name, tomes, seriesList = []) {
  const key = normalizeSearch(name.trim())
  const seriesById = new Map(seriesList.map(s => [s.id, s]))
  const spellings = new Map()
  const bySeries = new Map()
  const collaborators = new Map()
  const albums = []
  let writerCount = 0
  let pencillerCount = 0
  let readCount = 0
  const years = []

  for (const t of tomes) {
    const writers = splitNames(t.writer)
    const pencillers = splitNames(t.penciller)
    const isWriter = writers.some(n => normalizeSearch(n) === key)
    const isPenciller = pencillers.some(n => normalizeSearch(n) === key)
    if (!isWriter && !isPenciller) continue

    for (const n of [...writers, ...pencillers]) {
      if (normalizeSearch(n) === key) spellings.set(n, (spellings.get(n) || 0) + 1)
    }
    albums.push(t)
    if (isWriter) writerCount++
    if (isPenciller) pencillerCount++
    if (t.user_is_read) readCount++
    const y = parseInt(t.year, 10)
    if (y > 0) years.push(y)

    let entry = bySeries.get(t.series_id)
    if (!entry) {
      const s = seriesById.get(t.series_id)
      entry = {
        id: t.series_id,
        name: s?.name || t.series_name || '',
        cover_url: s?.cover_url || t.cover_url || null,
        writer: false, penciller: false, albums: 0, read: 0,
      }
      bySeries.set(t.series_id, entry)
    }
    entry.albums++
    if (t.user_is_read) entry.read++
    if (isWriter) entry.writer = true
    if (isPenciller) entry.penciller = true

    // Collaborateurs : les autres noms crédités sur le même album, comptés une fois par album.
    const others = new Map()
    for (const n of [...writers, ...pencillers]) {
      const k = normalizeSearch(n)
      if (k !== key && !others.has(k)) others.set(k, n)
    }
    for (const [k, n] of others) {
      const c = collaborators.get(k) || { name: n, count: 0 }
      c.count++
      collaborators.set(k, c)
    }
  }

  // Graphie la plus fréquente dans les métadonnées, sinon celle reçue.
  const displayName = [...spellings.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] || name

  return {
    name: displayName,
    albums,
    albumCount: albums.length,
    readCount,
    writerCount,
    pencillerCount,
    roleLabel: writerCount && pencillerCount ? 'Scénariste et dessinateur' : writerCount ? 'Scénariste' : pencillerCount ? 'Dessinateur' : '',
    years: years.length ? { from: Math.min(...years), to: Math.max(...years) } : null,
    series: [...bySeries.values()].sort((a, b) => b.albums - a.albums || a.name.localeCompare(b.name)),
    collaborators: [...collaborators.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name)),
  }
}

// Import de fiche (issue #42) : fusionne les fiches lues dans l'ordre de priorité (Bedetheque d'abord, puis Wikipédia),
// la première valeur non vide de chaque champ gagne.
export function mergeImports(results, fields) {
  const out = {}
  for (const data of results) {
    for (const k of fields) {
      if (data?.[k] && !out[k]) out[k] = data[k]
    }
  }
  return out
}

// Pages à lire pour « Récupérer », par ordre de priorité : Bedetheque, puis Wikipédia.
export function importSources(form) {
  return [
    ['Bedetheque', (form.bedetheque_url || '').trim()],
    ['Wikipédia', (form.wikipedia_url || '').trim()],
  ].filter(([, url]) => url)
}

// Bibliographie Bedetheque (issue #33) : séries de l'auteur absentes de la bibliothèque,
// reconnues par l'identifiant de série Bedetheque ou, à défaut, par le nom.
const bdtSeriesId = url => (String(url || '').match(/\/serie-(\d+)-/) || [])[1] || null
export function otherSeries(bibliography, seriesList = []) {
  const ids = new Set(seriesList.map(s => bdtSeriesId(s.bedetheque_url)).filter(Boolean))
  const names = new Set(seriesList.map(s => authorNameKey(s.name)))
  return (bibliography || [])
    .filter(b => !ids.has(bdtSeriesId(b.url)) && !names.has(authorNameKey(b.name)))
    .map(b => ({ ...b, years: b.from && b.to && b.to !== b.from ? `${b.from} à ${b.to}` : (b.from || '') }))
}
