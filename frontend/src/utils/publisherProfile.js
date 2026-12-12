// Page éditeur (issue #36) : construite depuis les albums de la bibliothèque, comme la fiche
// auteur (utils/authorProfile.js).
import { normalizeSearch } from './text'
import { splitNames } from './authorProfile'

export function publisherPath(name) {
  return `/publishers/${encodeURIComponent(name)}`
}

export function buildPublisherProfile(name, tomes, seriesList = []) {
  const key = normalizeSearch(name.trim())
  const seriesById = new Map(seriesList.map(s => [s.id, s]))
  const spellings = new Map()
  const bySeries = new Map()
  const authors = new Map()
  const albums = []
  let readCount = 0
  const years = []

  for (const t of tomes) {
    const publishers = splitNames(t.publisher)
    const match = publishers.filter(n => normalizeSearch(n) === key)
    if (!match.length) continue
    for (const n of match) spellings.set(n, (spellings.get(n) || 0) + 1)
    albums.push(t)
    if (t.user_is_read) readCount++
    const y = parseInt(t.year, 10)
    if (y > 0) years.push(y)

    let entry = bySeries.get(t.series_id)
    if (!entry) {
      const s = seriesById.get(t.series_id)
      entry = { id: t.series_id, name: s?.name || t.series_name || '', cover_url: s?.cover_url || t.cover_url || null, albums: 0, read: 0 }
      bySeries.set(t.series_id, entry)
    }
    entry.albums++
    if (t.user_is_read) entry.read++

    // Auteurs publiés : comptés une fois par album.
    const seen = new Map()
    for (const n of [...splitNames(t.writer), ...splitNames(t.penciller)]) {
      const k = normalizeSearch(n)
      if (!seen.has(k)) seen.set(k, n)
    }
    for (const [k, n] of seen) {
      const a = authors.get(k) || { name: n, count: 0 }
      a.count++
      authors.set(k, a)
    }
  }

  const displayName = [...spellings.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] || name
  return {
    name: displayName,
    albums,
    albumCount: albums.length,
    readCount,
    years: years.length ? { from: Math.min(...years), to: Math.max(...years) } : null,
    series: [...bySeries.values()].sort((a, b) => b.albums - a.albums || a.name.localeCompare(b.name)),
    authors: [...authors.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name)),
  }
}
