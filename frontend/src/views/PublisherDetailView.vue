<script setup>
// Page éditeur (issue #36), sur le modèle de la fiche auteur : construite depuis les albums
// de la bibliothèque (séries, lectures, années, auteurs publiés), plus logo, site web et
// description récupérés en ligne (Wikipédia/Wikidata) ou saisis à la main (« Éditer »).
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppLayout from '../components/layout/AppLayout.vue'
import SkeletonCards from '../components/ui/SkeletonCards.vue'
import SvgIcon from '../components/SvgIcon.vue'
import AppDialog from '../components/ui/AppDialog.vue'
import Hint from '../components/ui/Hint.vue'
import AlbumMiniGrid from '../components/library/AlbumMiniGrid.vue'
import { useTomesStore } from '../stores/tomes'
import { useLibraryStore } from '../stores/library'
import { useAuthStore } from '../stores/auth'
import { useNotificationStore } from '../stores/notifications'
import { usePublisherLogosStore } from '../stores/publisherLogos'
import { publishersApi } from '../api/publishers'
import { buildPublisherProfile, publisherPath } from '../utils/publisherProfile'
import { authorPath, authorNameKey } from '../utils/authorProfile'
import { formatPartialDate } from '../utils/authorDates'
import { truncateForReadMore } from '../utils/text'

const route = useRoute()
const tomesStore = useTomesStore()
const library = useLibraryStore()
const authStore = useAuthStore()
const notif = useNotificationStore()
const logos = usePublisherLogosStore()

onMounted(() => {
  if (!tomesStore.loaded && !tomesStore.loading) tomesStore.fetchAllTomes()
})

const requestedName = computed(() => String(route.params.name || ''))

// Précédent / suivant (issue #39) : ordre alphabétique de la page Auteurs.
const router = useRouter()
onMounted(() => { if (!library.authorsLoaded) library.fetchAuthors() })
const navList = computed(() => [...(library.authors.publishers || [])].sort((a, b) => a.name.localeCompare(b.name)))
const navIndex = computed(() => navList.value.findIndex(a => authorNameKey(a.name) === authorNameKey(requestedName.value)))
const prevItem = computed(() => (navIndex.value > 0 ? navList.value[navIndex.value - 1] : null))
const nextItem = computed(() => (navIndex.value >= 0 && navIndex.value < navList.value.length - 1 ? navList.value[navIndex.value + 1] : null))
const profile = computed(() => buildPublisherProfile(requestedName.value, tomesStore.tomes, library.series))
const canEdit = computed(() => authStore.hasPermission('library.metadata_edit'))

const online = ref(null)
const onlineLoading = ref(false)
const bioExpanded = ref(false)
const logoBroken = ref(false)

async function loadOnline() {
  online.value = null
  bioExpanded.value = false
  logoBroken.value = false
  onlineLoading.value = true
  const asked = requestedName.value
  try {
    const { data } = await publishersApi.profile(asked)
    if (asked === requestedName.value) online.value = data
  } catch {
    if (asked === requestedName.value) online.value = null
  } finally {
    if (asked === requestedName.value) onlineLoading.value = false
  }
}
onMounted(loadOnline)
watch(requestedName, loadOnline)

const found = computed(() => online.value?.status === 'found')
const logoUrl = computed(() => (found.value && !logoBroken.value ? online.value.logo_url : null))
const bioShort = computed(() => truncateForReadMore(online.value?.bio || '', 420))
const bioTruncated = computed(() => bioShort.value !== (online.value?.bio || ''))
const websiteLabel = computed(() => {
  try { return new URL(online.value.website).hostname.replace(/^www\./, '') } catch { return online.value?.website || '' }
})
const canRefresh = computed(() => canEdit.value && (!online.value?.locked || !!online.value?.source_url))

function applyOnline(data) {
  online.value = data
  logoBroken.value = false
  logos.setLogo(profile.value.name, data.status === 'found' ? data.logo_url : null)
}

const refreshing = ref(false)
async function refreshOnline() {
  refreshing.value = true
  try {
    const { data } = await publishersApi.refresh(profile.value.name)
    applyOnline(data)
    notif.success(data.status === 'found' ? 'Fiche actualisée' : 'Aucune fiche trouvée en ligne')
  } catch (e) {
    notif.error(e.response?.data?.detail || "Impossible d'actualiser la fiche")
  } finally {
    refreshing.value = false
  }
}

// ── Éditer la fiche ──
const FORM_FIELDS = ['bio', 'website', 'founded', 'country', 'logo_link', 'description', 'wikidata_id']
const editOpen = ref(false)
const form = ref({})
const saving = ref(false)
const importing = ref(false)
const previewBroken = ref(false)
function openEdit() {
  const o = found.value ? online.value : {}
  form.value = Object.fromEntries(FORM_FIELDS.map(k => [k, o[k] || '']))
  form.value.wikipedia_url = o.source === 'wikipedia' ? (o.source_url || '') : ''
  previewBroken.value = false
  editOpen.value = true
}
watch(() => form.value.logo_link, () => { previewBroken.value = false })
async function importWikipedia() {
  importing.value = true
  try {
    const { data } = await publishersApi.preview(profile.value.name, form.value.wikipedia_url.trim())
    for (const k of FORM_FIELDS) if (data[k]) form.value[k] = data[k]
    if (data.source_url) form.value.wikipedia_url = data.source_url
    notif.success('Fiche remplie depuis Wikipédia : vérifie puis enregistre')
  } catch (e) {
    notif.error(e.response?.data?.detail || 'Impossible de lire cette page')
  } finally {
    importing.value = false
  }
}
async function saveEdit() {
  saving.value = true
  try {
    const { data } = await publishersApi.edit({ name: profile.value.name, ...form.value })
    applyOnline(data)
    editOpen.value = false
    notif.success('Fiche enregistrée')
  } catch (e) {
    notif.error(e.response?.data?.detail || "Impossible d'enregistrer la fiche")
  } finally {
    saving.value = false
  }
}

const initials = computed(() => profile.value.name
  .split(/[\s-]+/).filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join(''))
function plural(n, word) {
  return `${n} ${word}${n > 1 ? 's' : ''}`
}
</script>

<template>
  <AppLayout>
    <main class="pub-main">
      <nav class="breadcrumb" data-testid="publisher-nav">
        <button class="breadcrumb-link" @click="router.push('/authors?tab=publishers')">Éditeurs</button>
        <span class="breadcrumb-sep">/</span>
        <span class="breadcrumb-current">{{ profile.name }}</span>
        <div class="breadcrumb-nav">
          <Hint :label="prevItem?.name">
            <button class="breadcrumb-chevron" :disabled="!prevItem" @click="router.push(publisherPath(prevItem.name))">‹</button>
          </Hint>
          <Hint :label="nextItem?.name">
            <button class="breadcrumb-chevron" :disabled="!nextItem" @click="router.push(publisherPath(nextItem.name))">›</button>
          </Hint>
        </div>
      </nav>
      <template v-if="!tomesStore.loaded">
        <div class="pub-head">
          <div class="sk pub-logo" />
          <div class="pub-head-text">
            <div class="sk sk-title" />
            <div class="sk sk-line sk-line-short" />
          </div>
        </div>
        <SkeletonCards class="pub-series-grid" :count="6" />
      </template>

      <template v-else>
        <header class="pub-head" data-testid="publisher-head">
          <div v-if="logoUrl" class="pub-logo pub-logo-img">
            <img :src="logoUrl" :alt="profile.name" data-testid="publisher-logo" @error="logoBroken = true" />
          </div>
          <div v-else class="pub-logo" aria-hidden="true">{{ initials }}</div>
          <div class="pub-head-text">
            <h1 class="pub-name">{{ profile.name }}</h1>
            <p v-if="found && online.description" class="pub-desc">{{ online.description }}</p>
            <p v-if="profile.albumCount" class="pub-stats">
              <span>{{ plural(profile.series.length, 'série') }}</span>
              <span class="pub-dot">·</span>
              <span>{{ plural(profile.albumCount, 'album') }}</span>
            </p>
            <div v-if="profile.albumCount" class="pub-actions">
              <button v-if="canEdit" class="hero-btn hero-btn-primary" @click="openEdit">
                <SvgIcon name="edit" class="btn-icon-svg" /> Éditer
              </button>
              <Hint v-if="canRefresh" label="Actualiser depuis Wikipédia">
                <button class="hero-btn hero-btn-outline hero-btn-icon" :disabled="refreshing" @click="refreshOnline">
                  <SvgIcon name="refresh" style="font-size:15px" :class="{ 'pub-spin': refreshing }" />
                </button>
              </Hint>
            </div>
          </div>
        </header>

        <section v-if="profile.albumCount && onlineLoading" class="pub-bio" aria-busy="true">
          <div class="sk sk-line" /><div class="sk sk-line" /><div class="sk sk-line sk-line-short" />
        </section>
        <template v-else-if="found">
          <section v-if="online.bio" class="pub-bio" data-testid="publisher-bio">
            <p class="pub-bio-text">
              {{ bioExpanded ? online.bio : bioShort }}
              <button v-if="bioTruncated" class="pub-readmore" @click="bioExpanded = !bioExpanded">{{ bioExpanded ? 'Réduire' : 'Lire la suite' }}</button>
            </p>
          </section>
          <section class="info-cards" data-testid="publisher-cards">
            <div class="info-card">
              <div class="info-card-label">Fondation</div>
              <div class="info-card-value">{{ formatPartialDate(online.founded) || '—' }}</div>
            </div>
            <div class="info-card">
              <div class="info-card-label">Pays</div>
              <div class="info-card-value">{{ online.country || '—' }}</div>
            </div>
            <div class="info-card">
              <div class="info-card-label">Site web</div>
              <div class="info-card-value">
                <a v-if="online.website" :href="online.website" target="_blank" rel="noopener">{{ websiteLabel }} ↗</a>
                <template v-else>—</template>
              </div>
            </div>
            <div class="info-card">
              <div class="info-card-label">Fiche externe</div>
              <div class="info-card-value">
                <a v-if="online.source_url" :href="online.source_url" target="_blank" rel="noopener">Wikipédia ↗</a>
                <template v-else>—</template>
              </div>
            </div>
          </section>
        </template>
        <p v-else-if="profile.albumCount && online?.status === 'unavailable'" class="pub-online-hint">
          Wikipédia ne répond pas pour le moment : la fiche sera cherchée à la prochaine visite.
        </p>

        <AppDialog v-if="editOpen" title="Éditer la fiche" :close-on-outside-click="false" @close="editOpen = false">
          <form class="pub-edit-box" data-testid="publisher-edit" @submit.prevent="saveEdit">
            <p class="pub-edit-title">Éditer la fiche de {{ profile.name }}</p>

            <label class="form-label" for="pe-wikipedia">Page Wikipédia</label>
            <div class="pub-edit-row">
              <input id="pe-wikipedia" v-model="form.wikipedia_url" class="form-control" type="url" placeholder="https://fr.wikipedia.org/wiki/…" />
              <button type="button" class="btn btn-secondary btn-sm" :disabled="importing || !form.wikipedia_url.trim()" @click="importWikipedia">{{ importing ? 'Lecture…' : 'Importer' }}</button>
            </div>
            <p class="pub-edit-help">Importer remplit les champs ci-dessous depuis cette page.</p>

            <label class="form-label" for="pe-website">Site web</label>
            <input id="pe-website" v-model="form.website" class="form-control" type="text" placeholder="https://…" />

            <label class="form-label" for="pe-logo">Lien du logo</label>
            <div class="pub-edit-row">
              <input id="pe-logo" v-model="form.logo_link" class="form-control" type="url" placeholder="https://…/logo.png" />
              <span v-if="form.logo_link && !previewBroken" class="pub-edit-preview"><img :src="form.logo_link" alt="" @error="previewBroken = true" /></span>
            </div>
            <p class="pub-edit-help">Image PNG, JPEG ou WebP (pas de SVG).</p>

            <label class="form-label" for="pe-bio">Description</label>
            <textarea id="pe-bio" v-model="form.bio" class="form-control pub-edit-bio" rows="6" />

            <div class="pub-edit-grid">
              <div>
                <label class="form-label" for="pe-founded">Fondation</label>
                <input id="pe-founded" v-model="form.founded" class="form-control" placeholder="AAAA" />
              </div>
              <div>
                <label class="form-label" for="pe-country">Pays</label>
                <input id="pe-country" v-model="form.country" class="form-control" />
              </div>
            </div>
            <p class="pub-edit-help">Une fiche éditée n'est plus remplacée par une recherche automatique.</p>

            <div class="pub-edit-btns">
              <button type="button" class="btn btn-ghost btn-sm" @click="editOpen = false">Annuler</button>
              <button type="submit" class="btn btn-primary btn-sm" :disabled="saving">{{ saving ? 'Enregistrement…' : 'Enregistrer' }}</button>
            </div>
          </form>
        </AppDialog>

        <p v-if="!profile.albumCount" class="pub-empty">Aucun album de cet éditeur dans la bibliothèque.</p>

        <template v-else>
          <section class="pub-section">
            <h2 class="pub-section-title">Séries</h2>
            <div class="pub-series-grid">
              <router-link v-for="s in profile.series" :key="s.id" :to="`/series/${s.id}`" class="pub-series-card" data-testid="publisher-series">
                <div class="pub-series-cover">
                  <img v-if="s.cover_url" :src="s.cover_url" :alt="s.name" loading="lazy" />
                  <span v-else class="pub-series-placeholder">📚</span>
                </div>
                <div class="pub-series-info">
                  <p class="pub-series-name">{{ s.name }}</p>
                  <p class="pub-series-count">{{ plural(s.albums, 'album') }}</p>
                </div>
              </router-link>
            </div>
          </section>

          <section class="pub-section">
            <h2 class="pub-section-title">Albums</h2>
            <AlbumMiniGrid :albums="profile.albums" />
          </section>

          <section v-if="profile.authors.length" class="pub-section">
            <h2 class="pub-section-title">Auteurs les plus publiés</h2>
            <div class="pub-authors">
              <router-link v-for="a in profile.authors.slice(0, 16)" :key="a.name" :to="authorPath(a.name)" class="pub-author" data-testid="publisher-author">
                <span class="pub-author-name">{{ a.name }}</span>
                <span class="pub-author-count">{{ plural(a.count, 'album') }}</span>
              </router-link>
            </div>
          </section>
        </template>
      </template>
    </main>
  </AppLayout>
</template>

<style scoped>

/* Fil d'Ariane et flèches précédent/suivant : même rendu que SeriesDetailView.vue. */
.breadcrumb { display: flex; align-items: center; gap: 6px; font-size: 0.875rem; color: var(--muted); margin-bottom: 16px; }
.breadcrumb-link { background: none; border: none; padding: 0; cursor: pointer; color: var(--vermilion); font-size: 0.875rem; font-family: var(--font); }
.breadcrumb-link:hover { text-decoration: underline; }
.breadcrumb-sep { color: var(--placeholder); }
.breadcrumb-current { color: var(--text); font-weight: 500; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.breadcrumb-nav { margin-left: auto; display: flex; gap: 4px; flex-shrink: 0; }
.breadcrumb-chevron {
  background: none; border: 1px solid var(--border); border-radius: var(--radius-sm);
  width: 28px; height: 28px; cursor: pointer; font-size: 1.1rem; line-height: 1;
  color: var(--text); display: flex; align-items: center; justify-content: center;
  transition: background 0.12s;
}
.breadcrumb-chevron:hover:not(:disabled) { background: var(--light); }
.breadcrumb-chevron:disabled { opacity: 0.3; cursor: default; }
.pub-main { flex: 1; padding: 24px 20px 40px; max-width: 1100px; }

.pub-head { display: flex; align-items: center; gap: 20px; margin-bottom: 28px; }
.pub-logo {
  width: 112px; height: 112px; border-radius: var(--radius); flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  background: var(--vermilion-light); color: var(--vermilion);
  font-family: var(--font-display); font-size: 2rem;
}
/* Fond clair même en thème sombre : la plupart des logos sont prévus pour un fond blanc. */
.pub-logo-img { background: #fff; box-shadow: 0 0 0 1px var(--border); padding: 10px; }
.pub-logo-img img { max-width: 100%; max-height: 100%; object-fit: contain; display: block; }
.pub-head-text { min-width: 0; display: flex; flex-direction: column; gap: 4px; flex: 1; }
.pub-head-text .sk-title { width: 260px; max-width: 70%; }
.pub-name { font-family: var(--font-display); font-weight: 400; text-transform: uppercase; font-size: 1.6rem; line-height: 1.15; color: var(--text); }
.pub-desc { font-size: 0.9rem; font-weight: 600; color: var(--vermilion); }
.pub-desc::first-letter { text-transform: uppercase; }
.pub-stats { display: flex; flex-wrap: wrap; gap: 4px 6px; font-size: 0.82rem; color: var(--muted); }
.pub-dot { opacity: 0.6; }
.pub-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 8px; }

/* Boutons du hero : même style que SeriesDetailView.vue (.hero-btn). */
.hero-btn {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 6px 12px;
  font-family: var(--font); font-size: 0.78rem; font-weight: 500; line-height: 1;
  text-transform: uppercase;
  border-radius: var(--radius-sm);
  cursor: pointer; border: 1px solid transparent;
  transition: background 0.15s, border-color 0.15s;
}
.hero-btn:disabled { opacity: 0.6; cursor: default; }
.hero-btn-primary { background: var(--vermilion); color: #fff; }
.hero-btn-primary:hover { background: var(--vermilion-dark); }
.hero-btn-outline { background: var(--surface); color: var(--text); border-color: var(--border); }
.hero-btn-outline:hover { background: var(--light); }
.hero-btn-icon { padding: 6px 8px; }
.pub-spin { animation: pub-spin 0.9s linear infinite; }
@keyframes pub-spin { to { transform: rotate(360deg); } }

.pub-bio { max-width: 760px; margin: -8px 0 20px; display: flex; flex-direction: column; gap: 8px; }
.pub-bio .sk-line { height: 12px; }
.pub-bio-text { font-size: 0.9rem; line-height: 1.6; color: var(--text); }
.pub-readmore { background: none; border: none; padding: 0; cursor: pointer; font: inherit; font-size: 0.84rem; font-weight: 600; color: var(--vermilion); margin-left: 4px; }
.pub-readmore:hover { text-decoration: underline; }
.pub-online-hint { font-size: 0.84rem; color: var(--muted); margin: -8px 0 24px; }

/* Cartes d'info : même rendu que SeriesDetailView.vue. */
.info-cards {
  display: flex; flex-wrap: wrap;
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  box-shadow: var(--shadow-sm); margin-bottom: 28px;
}
.info-card { flex: 1; min-width: 160px; position: relative; padding: 14px 18px; }
.info-card:not(:last-child)::after {
  content: '';
  position: absolute; top: 12px; bottom: 12px; right: 0;
  width: 1px; background: var(--border);
}
.info-card-label { font: 600 0.68rem var(--font); letter-spacing: .16em; text-transform: uppercase; color: var(--muted); margin-bottom: 5px; }
.info-card-value { font: 700 0.9375rem var(--font); color: var(--text); overflow-wrap: anywhere; }

.pub-edit-box {
  background: var(--surface-raised); border-radius: var(--radius); box-shadow: var(--shadow-lg);
  padding: 24px; width: min(620px, calc(100vw - 32px));
  max-height: calc(100vh - 48px); overflow-y: auto;
  display: flex; flex-direction: column; gap: 6px;
}
.pub-edit-box .form-label { margin-top: 8px; }
.pub-edit-title { font-size: 1rem; font-weight: 700; margin-bottom: 4px; }
.pub-edit-row { display: flex; align-items: center; gap: 8px; }
.pub-edit-row .form-control { flex: 1; min-width: 0; }
.pub-edit-preview { width: 64px; height: 40px; border-radius: var(--radius-sm); background: #fff; box-shadow: 0 0 0 1px var(--border); padding: 4px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; }
.pub-edit-preview img { max-width: 100%; max-height: 100%; object-fit: contain; }
.pub-edit-bio { resize: vertical; min-height: 110px; }
.pub-edit-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 12px; }
.pub-edit-help { font-size: 0.76rem; color: var(--muted); }
.pub-edit-btns { display: flex; gap: 8px; justify-content: flex-end; margin-top: 14px; }

.pub-empty { padding: 40px 0; text-align: center; color: var(--muted); font-size: 0.9rem; }
.pub-section { margin-bottom: 28px; }
.pub-section-title { font-size: 1rem; font-weight: 600; margin-bottom: 12px; }
.pub-series-grid { display: grid; gap: 14px; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); }
.pub-series-card {
  display: flex; flex-direction: column;
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  overflow: hidden; color: var(--text); text-decoration: none; box-shadow: var(--shadow-sm);
  transition: box-shadow 0.18s, transform 0.18s;
}
.pub-series-card:hover { text-decoration: none; transform: translateY(-2px); box-shadow: 0 0 0 1.5px var(--primary), var(--shadow-lg); }
.pub-series-cover { aspect-ratio: 0.71; background: var(--light); }
.pub-series-cover img { width: 100%; height: 100%; object-fit: cover; display: block; }
.pub-series-placeholder { display: flex; align-items: center; justify-content: center; height: 100%; font-size: 2rem; color: var(--placeholder); }
.pub-series-info { padding: 8px 10px; border-top: 1px solid var(--border); }
.pub-series-name { font-size: 0.8125rem; font-weight: 600; line-height: 1.3; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; }
.pub-series-count { font-size: 0.74rem; color: var(--muted); }
.pub-authors { display: flex; flex-wrap: wrap; gap: 8px; }
.pub-author {
  display: inline-flex; align-items: baseline; gap: 8px;
  padding: 6px 12px; border-radius: 999px;
  background: var(--surface); border: 1px solid var(--border);
  color: var(--text); text-decoration: none; font-size: 0.82rem; transition: border-color 0.15s;
}
.pub-author:hover { border-color: var(--vermilion); text-decoration: none; }
.pub-author-name { font-weight: 600; }
.pub-author-count { font-size: 0.72rem; color: var(--muted); }

@media (max-width: 620px) {
  .pub-head { flex-direction: column; align-items: flex-start; gap: 12px; }
  .pub-logo { width: 88px; height: 88px; font-size: 1.5rem; }
  .pub-series-grid { grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); }
  .pub-edit-grid { grid-template-columns: 1fr; }
}
</style>
