// Dates des fiches auteur (issue #32) : Wikidata donne "AAAA-MM-JJ", "AAAA-MM" ou "AAAA"
// selon ce qui est connu. Affichage en toutes lettres, âge seulement si calculable.
const MONTHS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']

function parts(iso) {
  const m = /^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?$/.exec(iso || '')
  if (!m) return null
  return { y: +m[1], m: m[2] ? +m[2] : null, d: m[3] ? +m[3] : null }
}

export function formatPartialDate(iso) {
  const p = parts(iso)
  if (!p) return ''
  if (p.m && p.d) return `${p.d === 1 ? '1er' : p.d} ${MONTHS[p.m - 1]} ${p.y}`
  if (p.m) return `${MONTHS[p.m - 1]} ${p.y}`
  return String(p.y)
}

export function yearOf(iso) {
  return parts(iso)?.y ?? null
}

// Âge à la date de décès, ou aujourd'hui. Avec seulement des années, l'âge peut être faux
// d'un an : on ne l'affiche alors pas.
export function ageAt(birth, death, today = new Date()) {
  const b = parts(birth)
  if (!b || !b.m || !b.d) return null
  const e = death ? parts(death) : { y: today.getFullYear(), m: today.getMonth() + 1, d: today.getDate() }
  if (!e || !e.m || !e.d) return null
  let age = e.y - b.y
  if (e.m < b.m || (e.m === b.m && e.d < b.d)) age--
  return age >= 0 ? age : null
}

export function lifeYears(profile) {
  const b = yearOf(profile?.birth_date)
  const d = yearOf(profile?.death_date)
  if (!b && !d) return ''
  if (b && d) return `${b} – ${d}`
  return b ? `Né${profile.gender === 'f' ? 'e' : ''} en ${b}` : `Mort${profile.gender === 'f' ? 'e' : ''} en ${d}`
}

// « Né le 5 avril 1955 à Kiyosu (Japon) », « Mort le 1er mars 2024, à 68 ans ».
export function lifeDetails(profile, today = new Date()) {
  if (!profile) return []
  const e = profile.gender === 'f' ? 'e' : ''
  const lines = []
  if (profile.birth_date) {
    const date = formatPartialDate(profile.birth_date)
    const prefix = parts(profile.birth_date)?.d ? 'le' : 'en'
    let line = `Né${e} ${prefix} ${date}`
    if (profile.birth_place) line += ` à ${profile.birth_place}`
    if (profile.country && profile.country !== profile.birth_place) line += ` (${profile.country})`
    if (!profile.death_date) {
      const age = ageAt(profile.birth_date, null, today)
      if (age !== null) line += `, ${age} ans`
    }
    lines.push(line)
  }
  if (profile.death_date) {
    const prefix = parts(profile.death_date)?.d ? 'le' : 'en'
    let line = `Mort${e} ${prefix} ${formatPartialDate(profile.death_date)}`
    const age = ageAt(profile.birth_date, profile.death_date)
    if (age !== null) line += `, à ${age} ans`
    lines.push(line)
  }
  return lines
}
