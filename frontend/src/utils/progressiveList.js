// Affichage progressif des grandes grilles (issue #19) : on ne rend que les premières
// cartes, et un lot de plus chaque fois que le bas de la liste approche (IntersectionObserver
// sur une sentinelle placée après la grille). Tri, filtres et sélection travaillent
// toujours sur la liste complète ; seul le rendu est limité.
import { ref, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'

export const PROGRESSIVE_BATCH = 60

// Nombre de cartes rendues par liste, gardé le temps de la session : au retour sur la page
// (fiche album → Précédent), la grille repart à la même longueur, sans perdre la position.
const remembered = new Map()

export function nextLimit(limit, total, batch = PROGRESSIVE_BATCH) {
  return Math.min(Math.max(limit, 0) + batch, Math.max(total, batch))
}

export function initialLimit(key, batch = PROGRESSIVE_BATCH, store = remembered) {
  const saved = store.get(key)
  return Number.isInteger(saved) && saved > batch ? saved : batch
}

/**
 * @param source  ref/computed du tableau complet
 * @param options key : nom de la liste (mémorisation) ; resetOn : getter dont un changement
 *                (recherche, lettre, filtres, tri) ramène au premier lot ; batch
 * @returns { items, hasMore, sentinel } : items à passer au v-for, sentinel à poser en ref
 *          sur un élément vide après la grille
 */
export function useProgressiveList(source, { key, resetOn, batch = PROGRESSIVE_BATCH } = {}) {
  const limit = ref(initialLimit(key, batch))
  const items = computed(() => source.value.slice(0, limit.value))
  const hasMore = computed(() => limit.value < source.value.length)
  const sentinel = ref(null)
  let observer = null

  function setLimit(n) {
    limit.value = n
    if (key) remembered.set(key, n)
  }

  async function more() {
    if (!hasMore.value) return
    setLimit(nextLimit(limit.value, source.value.length, batch))
    // Sur un grand écran, la sentinelle peut rester dans la zone d'anticipation après ce
    // lot : l'observer ne se redéclenche que sur un changement d'intersection, donc on la
    // réobserve (ce qui produit une nouvelle mesure immédiate).
    await nextTick()
    if (observer && sentinel.value) {
      observer.unobserve(sentinel.value)
      observer.observe(sentinel.value)
    }
  }

  if (resetOn) watch(resetOn, () => setLimit(batch))

  onMounted(() => {
    if (typeof IntersectionObserver === 'undefined') { setLimit(Infinity); return }
    // Anticipation large : le lot suivant est rendu bien avant d'arriver en bas.
    observer = new IntersectionObserver(
      entries => { if (entries.some(e => e.isIntersecting)) more() },
      { rootMargin: '0px 0px 1500px 0px' },
    )
    watch(sentinel, (el, old) => {
      if (old) observer.unobserve(old)
      if (el) observer.observe(el)
    }, { immediate: true })
  })
  onBeforeUnmount(() => { observer?.disconnect(); observer = null })

  return { items, hasMore, sentinel }
}
