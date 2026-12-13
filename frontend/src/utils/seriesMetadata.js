// Fenêtre « Modifier la série » : ce qui est envoyé est écrit dans le ComicInfo.xml de CHAQUE
// album de la série. Les champs auteur y sont préremplis avec les auteurs de tous les albums
// réunis : les renvoyer sans modification créditait chaque album de tous les auteurs de la
// série. Seuls les champs réellement modifiés (et non vides) partent donc.
export const SERIES_COMICINFO_FIELDS = ['Series', 'Penciller', 'Writer', 'Publisher', 'LanguageISO']

export function seriesMetadataPatch(form, original) {
  const patch = {}
  for (const k of SERIES_COMICINFO_FIELDS) {
    const v = (form[k] || '').trim()
    if (v && v !== (original?.[k] || '').trim()) patch[k] = v
  }
  return patch
}

// Les albums de la série n'ont pas tous la même valeur pour ce champ (ordre et casse ignorés).
export function variesAcrossTomes(tomes, field) {
  const norm = v => (v || '').split(',').map(s => s.trim().toLowerCase()).filter(Boolean).sort().join(',')
  return new Set((tomes || []).map(t => norm(t[field]))).size > 1
}
