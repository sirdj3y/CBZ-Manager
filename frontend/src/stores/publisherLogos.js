// Logos des fiches éditeur (issue #36) pour la page Auteurs (onglet Éditeurs) et la
// recherche : même principe que stores/authorPhotos.js.
import { defineStore } from 'pinia'
import { ref } from 'vue'
import { publishersApi } from '../api/publishers'
import { authorNameKey } from '../utils/authorProfile'

export const usePublisherLogosStore = defineStore('publisherLogos', () => {
  const byKey = ref({})
  const loaded = ref(false)
  let pending = null

  function ensure(force = false) {
    if (loaded.value && !force) return Promise.resolve()
    if (!pending) {
      pending = publishersApi.logos()
        .then(({ data }) => {
          byKey.value = Object.fromEntries(data.map(p => [p.name_key, p.logo_url]))
          loaded.value = true
        })
        .catch(() => {})
        .finally(() => { pending = null })
    }
    return pending
  }

  function logoFor(name) {
    return byKey.value[authorNameKey(name)] || null
  }

  function setLogo(name, url) {
    const key = authorNameKey(name)
    const next = { ...byKey.value }
    if (url) next[key] = url
    else delete next[key]
    byKey.value = next
  }

  return { byKey, loaded, ensure, logoFor, setLogo }
})
