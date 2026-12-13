// Photos des fiches auteur (issues #32, #34) pour la page Auteurs et la recherche globale :
// chargées une fois, rattachées au nom normalisé comme côté serveur (casse, accents, espaces).
import { defineStore } from 'pinia'
import { ref } from 'vue'
import { authorsApi } from '../api/authors'
import { authorNameKey } from '../utils/authorProfile'

export const useAuthorPhotosStore = defineStore('authorPhotos', () => {
  const byKey = ref({})
  const loaded = ref(false)
  let pending = null

  function ensure(force = false) {
    if (loaded.value && !force) return Promise.resolve()
    if (!pending) {
      pending = authorsApi.photos()
        .then(({ data }) => {
          byKey.value = Object.fromEntries(data.map(p => [p.name_key, p.photo_url]))
          loaded.value = true
        })
        .catch(() => {})
        .finally(() => { pending = null })
    }
    return pending
  }

  function photoFor(name) {
    return byKey.value[authorNameKey(name)] || null
  }

  function setPhoto(name, url) {
    const key = authorNameKey(name)
    const next = { ...byKey.value }
    if (url) next[key] = url
    else delete next[key]
    byKey.value = next
  }

  return { byKey, loaded, ensure, photoFor, setPhoto }
})
