import { defineStore } from 'pinia'
import { ref } from 'vue'
import { authorsApi } from '../api/authors'
import { useLibraryStore } from './library'
import { useAuthorPhotosStore } from './authorPhotos'
import { usePublisherLogosStore } from './publisherLogos'

// « Mettre à jour les auteurs et éditeurs » (menu Scanner, issue #44) : lecture des pages
// série Bedetheque utiles, puis fiches auteur et éditeur, en tâche de fond côté serveur.
// Même principe que missingAlbums.scanProgress : progression visible depuis toute page.
export const useAuthorSyncStore = defineStore('authorSync', () => {
  const progress = ref({ status: 'idle', phase: null, processed: 0, total: 0 })
  let timer = null

  function poll() {
    clearInterval(timer)
    timer = setInterval(async () => {
      try {
        const { data } = await authorsApi.syncStatus()
        progress.value = data
        if (data.status !== 'running') {
          clearInterval(timer)
          useLibraryStore().fetchAuthors()
          useAuthorPhotosStore().ensure(true)
          usePublisherLogosStore().ensure(true)
        }
      } catch {
        clearInterval(timer)
        progress.value = { ...progress.value, status: 'error' }
      }
    }, 2000)
  }

  async function trigger() {
    const { data } = await authorsApi.sync()
    progress.value = { ...data, status: 'running' }
    poll()
  }

  return { progress, trigger }
})
