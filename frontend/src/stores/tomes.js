import { defineStore } from 'pinia'
import { ref, watch } from 'vue'
import client from '../api/client'
import { useLibraryStore } from './library'

export const useTomesStore = defineStore('tomes', () => {
  const tomes = ref([])
  const loading = ref(false)
  // Premier chargement terminé (réussi ou non) : distingue « pas encore chargé » (squelettes,
  // issue #18) de « bibliothèque vide ».
  const loaded = ref(false)

  async function fetchAllTomes() {
    const library = useLibraryStore()
    loading.value = true
    try {
      const { data } = await client.get('/api/tomes', { params: { show_hidden: library.showHidden } })
      tomes.value = data
    } finally {
      loading.value = false
      loaded.value = true
    }
  }

  return { tomes, loading, loaded, fetchAllTomes }
})
