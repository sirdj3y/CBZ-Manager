// Couleur stable par nom pour les initiales (recherche globale, grille des auteurs).
const AVATAR_HUES = [12, 28, 190, 265, 320, 150, 45]

export function avatarColor(name) {
  let hash = 0
  for (const ch of name || '') hash = (hash * 31 + ch.charCodeAt(0)) >>> 0
  return `hsl(${AVATAR_HUES[hash % AVATAR_HUES.length]}, 58%, 52%)`
}

export function initialsOf(name) {
  return (name || '').split(/[\s-]+/).filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join('')
}
