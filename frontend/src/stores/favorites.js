import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { favoritesApi } from '../api/favorites'
import { useNotificationStore } from './notifications'

// Favoris personnels (séries et albums) du compte connecté. Chargés une fois (AppLayout),
// puis tenus à jour localement à chaque clic sur un cœur (mise à jour optimiste, annulée si
// le serveur refuse). Les cœurs des cartes, des fiches et des menus « ⋯ », la section
// « Favoris » du menu de gauche et le filtre « Favoris » lisent tous ce store.
export const useFavoritesStore = defineStore('favorites', () => {
  const seriesIds = ref([]) // ordre choisi par l'utilisateur (menu de gauche)
  const tomeIds = ref([])
  const loaded = ref(false)

  const seriesSet = computed(() => new Set(seriesIds.value))
  const tomeSet = computed(() => new Set(tomeIds.value))

  async function refresh() {
    try {
      const { data } = await favoritesApi.list()
      seriesIds.value = data.series_ids
      tomeIds.value = data.tome_ids
      loaded.value = true
    } catch { /* pas bloquant */ }
  }

  const isSeries = (id) => seriesSet.value.has(id)
  const isTome = (id) => tomeSet.value.has(id)

  async function toggle(kind, id) {
    const list = kind === 'series' ? seriesIds : tomeIds
    const was = list.value.includes(id)
    list.value = was ? list.value.filter(x => x !== id) : [...list.value, id]
    try {
      if (kind === 'series') await (was ? favoritesApi.removeSeries(id) : favoritesApi.addSeries(id))
      else await (was ? favoritesApi.removeTome(id) : favoritesApi.addTome(id))
    } catch (e) {
      list.value = was ? [...list.value, id] : list.value.filter(x => x !== id)
      useNotificationStore().error(e.response?.data?.detail || 'Impossible de modifier les favoris')
    }
  }
  const toggleSeries = (id) => toggle('series', id)
  const toggleTome = (id) => toggle('tome', id)

  // Ordre local déjà à jour (glisser-déposer, voir AppLayout) : on persiste seulement.
  async function reorderSeries(ids) {
    seriesIds.value = ids
    try {
      await favoritesApi.reorderSeries(ids)
    } catch {
      await refresh()
    }
  }

  return { seriesIds, tomeIds, loaded, refresh, isSeries, isTome, toggleSeries, toggleTome, reorderSeries }
})
