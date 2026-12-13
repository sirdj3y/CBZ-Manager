<script setup>
// Fiche auteur (issue #31) : construite à partir des albums de la bibliothèque (rôles,
// séries, lectures, années, collaborateurs), plus photo, dates et biographie récupérées en
// ligne (Wikipédia, issue #32 ; Bedetheque ensuite, issue #33) ou saisies à la main
// (« Éditer la fiche », issue #34). Initiales sans photo.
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
import { authorsApi } from '../api/authors'
import { useAuthorPhotosStore } from '../stores/authorPhotos'
import { buildAuthorProfile, authorPath, authorNameKey, mergeImports, importSources, otherSeries } from '../utils/authorProfile'
import { lifeYears, ageAt, formatPartialDate } from '../utils/authorDates'
import { truncateForReadMore } from '../utils/text'

const route = useRoute()
const tomesStore = useTomesStore()
const library = useLibraryStore()

onMounted(() => {
  if (!tomesStore.loaded && !tomesStore.loading) tomesStore.fetchAllTomes()
})

const requestedName = computed(() => String(route.params.name || ''))

// Précédent / suivant (issue #39) : ordre alphabétique de la page Auteurs.
const router = useRouter()
onMounted(() => { if (!library.authorsLoaded) library.fetchAuthors() })
const navList = computed(() => [...(library.authors.authors || [])].sort((a, b) => a.name.localeCompare(b.name)))
const navIndex = computed(() => navList.value.findIndex(a => authorNameKey(a.name) === authorNameKey(requestedName.value)))
const prevItem = computed(() => (navIndex.value > 0 ? navList.value[navIndex.value - 1] : null))
const nextItem = computed(() => (navIndex.value >= 0 && navIndex.value < navList.value.length - 1 ? navList.value[navIndex.value + 1] : null))
const profile = computed(() => buildAuthorProfile(requestedName.value, tomesStore.tomes, library.series))

// ── Fiche en ligne (photo, dates, biographie) ──
const authStore = useAuthStore()
const notif = useNotificationStore()
const canEdit = computed(() => authStore.hasPermission('library.metadata_edit'))
const online = ref(null)        // réponse de /api/authors/profile
const onlineLoading = ref(false)
const bioExpanded = ref(false)
const photoBroken = ref(false)

async function loadOnline() {
  online.value = null
  bioExpanded.value = false
  photoBroken.value = false
  onlineLoading.value = true
  const asked = requestedName.value
  try {
    const { data } = await authorsApi.profile(asked)
    if (asked === requestedName.value) online.value = data
  } catch {
    if (asked === requestedName.value) online.value = null  // auteur absent : pas de fiche
  } finally {
    if (asked === requestedName.value) onlineLoading.value = false
  }
}
onMounted(loadOnline)
watch(requestedName, loadOnline)

const found = computed(() => online.value?.status === 'found')
const photoUrl = computed(() => (found.value && !photoBroken.value ? online.value.photo_url : null))
const years = computed(() => (found.value ? lifeYears(online.value) : ''))
const bioShort = computed(() => truncateForReadMore(online.value?.bio || '', 420))
const bioTruncated = computed(() => bioShort.value !== (online.value?.bio || ''))

// Cartes d'info, comme sur une série : naissance, décès ou âge, nationalité, fiche externe.
const cards = computed(() => {
  const o = found.value ? online.value : null
  if (!o) return null
  const age = ageAt(o.birth_date, o.death_date || null)
  const out = [{ label: 'Naissance', value: formatPartialDate(o.birth_date) || '—', sub: o.birth_place || '' }]
  if (o.death_date) out.push({ label: 'Mort', value: formatPartialDate(o.death_date), sub: age !== null ? `à ${age} ans` : '' })
  else out.push({ label: 'Âge', value: age !== null ? `${age} ans` : '—', sub: '' })
  out.push({ label: 'Nationalité', value: o.country || '—', sub: '' })
  return out
})
const externalLinks = computed(() => {
  const o = online.value
  if (!o) return []
  const links = []
  if (o.wikipedia_url) links.push({ label: 'Wikipédia', url: o.wikipedia_url })
  if (o.bedetheque_url) links.push({ label: 'Bedetheque.com', url: o.bedetheque_url })
  return links
})
const canRefresh = computed(() => canEdit.value && (!online.value?.locked || !!online.value?.wikipedia_url || !!online.value?.bedetheque_url))
// Séries de la bibliographie Bedetheque absentes de la bibliothèque (issue #33).
const moreSeries = computed(() => otherSeries(online.value?.bibliography, library.series))

const photos = useAuthorPhotosStore()
function applyOnline(data) {
  online.value = data
  photoBroken.value = false
  photos.setPhoto(profile.value.name, data.status === 'found' ? data.photo_url : null)
}

const refreshing = ref(false)
async function refreshOnline() {
  refreshing.value = true
  try {
    const { data } = await authorsApi.refresh(profile.value.name)
    applyOnline(data)
    notif.success(data.status === 'found' ? 'Fiche actualisée' : 'Aucune fiche trouvée en ligne')
  } catch (e) {
    notif.error(e.response?.data?.detail || "Impossible d'actualiser la fiche")
  } finally {
    refreshing.value = false
  }
}

// ── Éditer la fiche (issue #34) ──
const FORM_FIELDS = ['bio', 'native_name', 'birth_date', 'death_date', 'birth_place', 'country', 'photo_link',
  'bedetheque_url', 'description', 'gender', 'wikidata_id', 'photo_credit', 'photo_source_url']
const editOpen = ref(false)
const form = ref({})
const saving = ref(false)
const importing = ref(false)
const previewBroken = ref(false)
function openEdit() {
  const o = online.value?.status === 'found' ? online.value : {}
  form.value = Object.fromEntries(FORM_FIELDS.map(k => [k, o[k] || '']))
  form.value.wikipedia_url = o.wikipedia_url || ''
  // Lien relevé sur une fiche album ou série, proposé même sans fiche (issue #33).
  form.value.bedetheque_url = o.bedetheque_url || online.value?.bedetheque_url || ''
  previewBroken.value = false
  editOpen.value = true
}
watch(() => form.value.photo_link, () => { previewBroken.value = false })
// Un seul « Importer » pour les deux liens (issues #41, #42) : lit chaque page renseignée,
// Bedetheque d'abord puis Wikipédia pour compléter, sans rien enregistrer.
const canImport = computed(() => !!(form.value.wikipedia_url?.trim() || form.value.bedetheque_url?.trim()))
async function importFiches() {
  const sources = importSources(form.value)
  importing.value = true
  try {
    const settled = await Promise.allSettled(sources.map(([, url]) => authorsApi.preview(profile.value.name, url)))
    const ok = [], failed = []
    settled.forEach((r, i) => {
      if (r.status === 'fulfilled') ok.push([sources[i][0], r.value.data])
      else failed.push(`${sources[i][0]} : ${r.reason?.response?.data?.detail || 'impossible de lire cette page'}`)
    })
    const merged = mergeImports(ok.map(([, d]) => d), FORM_FIELDS.filter(k => k !== 'bedetheque_url'))
    Object.assign(form.value, merged)
    const wiki = ok.find(([name]) => name === 'Wikipédia')
    if (wiki?.[1].wikipedia_url) form.value.wikipedia_url = wiki[1].wikipedia_url
    if (ok.length) notif.success(`Fiche remplie depuis ${ok.map(([n]) => n).join(' et ')} : vérifie puis enregistre`)
    for (const msg of failed) notif.error(msg)
  } finally {
    importing.value = false
  }
}
async function saveEdit() {
  saving.value = true
  try {
    const { data } = await authorsApi.edit({ name: profile.value.name, ...form.value })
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


function seriesRole(s) {
  if (s.writer && s.penciller) return 'Scénario et dessin'
  return s.writer ? 'Scénario' : 'Dessin'
}

function plural(n, word) {
  return `${n} ${word}${n > 1 ? 's' : ''}`
}

</script>

<template>
  <AppLayout>
    <main class="author-main">
      <nav class="breadcrumb" data-testid="author-nav">
        <button class="breadcrumb-link" @click="router.push('/authors')">Auteurs</button>
        <span class="breadcrumb-sep">/</span>
        <span class="breadcrumb-current">{{ profile.name }}</span>
        <div class="breadcrumb-nav">
          <Hint :label="prevItem?.name">
            <button class="breadcrumb-chevron" :disabled="!prevItem" @click="router.push(authorPath(prevItem.name))">‹</button>
          </Hint>
          <Hint :label="nextItem?.name">
            <button class="breadcrumb-chevron" :disabled="!nextItem" @click="router.push(authorPath(nextItem.name))">›</button>
          </Hint>
        </div>
      </nav>
      <template v-if="!tomesStore.loaded">
        <div class="author-head">
          <div class="sk author-avatar" />
          <div class="author-head-text">
            <div class="sk sk-title" />
            <div class="sk sk-line sk-line-short" />
          </div>
        </div>
        <SkeletonCards class="author-series-grid" :count="6" />
      </template>

      <template v-else>
        <header class="author-head" data-testid="author-head">
          <img v-if="photoUrl" :src="photoUrl" :alt="profile.name" class="author-avatar author-photo" data-testid="author-photo" @error="photoBroken = true" />
          <div v-else class="author-avatar" aria-hidden="true">{{ initials }}</div>
          <div class="author-head-text">
            <h1 class="author-name">
              {{ profile.name }}
              <span v-if="found && online.native_name" class="author-native">{{ online.native_name }}</span>
            </h1>
            <p v-if="profile.roleLabel" class="author-role">{{ profile.roleLabel }}</p>
            <p v-if="years || (found && online.country)" class="author-life" data-testid="author-years">
              <span v-if="years">{{ years }}</span>
              <template v-if="years && found && online.country"><span class="author-dot">·</span></template>
              <span v-if="found && online.country">{{ online.country }}</span>
            </p>
            <p v-if="profile.albumCount" class="author-stats">
              <span>{{ plural(profile.series.length, 'série') }}</span>
              <span class="author-dot">·</span>
              <span>{{ plural(profile.albumCount, 'album') }}</span>
            </p>
            <div v-if="profile.albumCount" class="author-actions">
              <button v-if="canEdit" class="hero-btn hero-btn-primary" @click="openEdit">
                <SvgIcon name="edit" class="btn-icon-svg" /> Éditer
              </button>
              <Hint v-if="canRefresh" label="Actualiser la fiche">
                <button class="hero-btn hero-btn-outline hero-btn-icon" :disabled="refreshing" @click="refreshOnline">
                  <SvgIcon name="refresh" style="font-size:15px" :class="{ 'author-spin': refreshing }" />
                </button>
              </Hint>
            </div>
          </div>
        </header>

        <!-- Biographie et cartes d'info (fiche en ligne ou saisie à la main) -->
        <section v-if="profile.albumCount && onlineLoading" class="author-bio" aria-busy="true">
          <div class="sk sk-line" /><div class="sk sk-line" /><div class="sk sk-line sk-line-short" />
        </section>
        <template v-else-if="found">
          <section v-if="online.bio" class="author-bio" data-testid="author-bio">
            <p class="author-bio-text">
              {{ bioExpanded ? online.bio : bioShort }}
              <button v-if="bioTruncated" class="author-readmore" @click="bioExpanded = !bioExpanded">{{ bioExpanded ? 'Réduire' : 'Lire la suite' }}</button>
            </p>
          </section>
          <section class="info-cards" data-testid="author-cards">
            <div v-for="c in cards" :key="c.label" class="info-card">
              <div class="info-card-label">{{ c.label }}</div>
              <div class="info-card-value">{{ c.value }}</div>
              <div v-if="c.sub" class="info-card-sub">{{ c.sub }}</div>
            </div>
            <div class="info-card">
              <div class="info-card-label">Fiche externe</div>
              <div class="info-card-value info-card-links">
                <a v-for="l in externalLinks" :key="l.url" :href="l.url" target="_blank" rel="noopener">{{ l.label }} ↗</a>
                <template v-if="!externalLinks.length">—</template>
              </div>
            </div>
          </section>
        </template>
        <p v-else-if="profile.albumCount && online?.status === 'unavailable'" class="author-online-hint">
          Wikipédia ne répond pas pour le moment : la fiche sera cherchée à la prochaine visite.
        </p>

        <AppDialog v-if="editOpen" title="Éditer la fiche" :close-on-outside-click="false" @close="editOpen = false">
          <form class="author-edit-box" data-testid="author-edit" @submit.prevent="saveEdit">
            <p class="author-edit-title">Éditer la fiche de {{ profile.name }}</p>

            <div class="author-edit-grid">
              <div>
                <label class="form-label" for="ae-wikipedia">Page Wikipédia</label>
                <input id="ae-wikipedia" v-model="form.wikipedia_url" class="form-control" type="url" placeholder="https://fr.wikipedia.org/wiki/…" />
              </div>
              <div>
                <label class="form-label" for="ae-bedetheque">Page Bedetheque</label>
                <input id="ae-bedetheque" v-model="form.bedetheque_url" class="form-control" type="url" placeholder="https://www.bedetheque.com/auteur-…" />
              </div>
            </div>
            <div class="author-edit-import">
              <button type="button" class="btn-bedetheque" data-testid="import-fiches" :disabled="importing || !canImport" @click="importFiches">
                <SvgIcon name="search" class="btn-icon-svg" /> {{ importing ? 'Lecture…' : 'Récupérer' }}
              </button>
            </div>

            <label class="form-label" for="ae-photo">Lien de la photo</label>
            <div class="author-edit-row">
              <input id="ae-photo" v-model="form.photo_link" class="form-control" type="url" placeholder="https://…/photo.jpg" />
              <img v-if="form.photo_link && !previewBroken" :src="form.photo_link" alt="" class="author-edit-preview" @error="previewBroken = true" />
            </div>

            <label class="form-label" for="ae-bio">Biographie</label>
            <textarea id="ae-bio" v-model="form.bio" class="form-control author-edit-bio" rows="6" />

            <div class="author-edit-grid">
              <div>
                <label class="form-label" for="ae-birth">Naissance</label>
                <input id="ae-birth" v-model="form.birth_date" class="form-control" placeholder="AAAA-MM-JJ" />
              </div>
              <div>
                <label class="form-label" for="ae-place">Lieu de naissance</label>
                <input id="ae-place" v-model="form.birth_place" class="form-control" />
              </div>
              <div>
                <label class="form-label" for="ae-death">Décès</label>
                <input id="ae-death" v-model="form.death_date" class="form-control" placeholder="AAAA-MM-JJ" />
              </div>
              <div>
                <label class="form-label" for="ae-country">Nationalité</label>
                <input id="ae-country" v-model="form.country" class="form-control" />
              </div>
              <div>
                <label class="form-label" for="ae-native">Nom d'origine</label>
                <input id="ae-native" v-model="form.native_name" class="form-control" />
              </div>
            </div>
            <p class="author-edit-help">Dates : année seule, année et mois, ou date complète. Une fiche éditée n'est plus remplacée par une recherche automatique.</p>

            <div class="author-edit-btns">
              <button type="button" class="btn btn-ghost btn-sm" @click="editOpen = false">Annuler</button>
              <button type="submit" class="btn btn-primary btn-sm" :disabled="saving">{{ saving ? 'Enregistrement…' : 'Enregistrer' }}</button>
            </div>
          </form>
        </AppDialog>

        <p v-if="!profile.albumCount" class="author-empty">Aucun album de cet auteur dans la bibliothèque.</p>

        <template v-else>
          <section class="author-section">
            <h2 class="author-section-title">Séries</h2>
            <div class="author-series-grid">
              <router-link
                v-for="s in profile.series" :key="s.id"
                :to="`/series/${s.id}`"
                class="author-series-card"
                data-testid="author-series"
              >
                <div class="author-series-cover">
                  <img v-if="s.cover_url" :src="s.cover_url" :alt="s.name" loading="lazy" />
                  <span v-else class="author-series-placeholder">📚</span>
                </div>
                <div class="author-series-info">
                  <p class="author-series-name">{{ s.name }}</p>
                  <p class="author-series-role">{{ seriesRole(s) }}</p>
                  <p class="author-series-count">{{ plural(s.albums, 'album') }}</p>
                </div>
              </router-link>
            </div>
          </section>

          <section class="author-section">
            <h2 class="author-section-title">Albums</h2>
            <AlbumMiniGrid :albums="profile.albums" />
          </section>

          <section v-if="profile.collaborators.length" class="author-section">
            <h2 class="author-section-title">Collaborateurs fréquents</h2>
            <div class="author-collabs">
              <router-link
                v-for="c in profile.collaborators.slice(0, 12)" :key="c.name"
                :to="authorPath(c.name)"
                class="author-collab"
                data-testid="author-collab"
              >
                <span class="author-collab-name">{{ c.name }}</span>
                <span class="author-collab-count">{{ plural(c.count, 'album') }}</span>
              </router-link>
            </div>
          </section>

          <section v-if="moreSeries.length" class="author-section">
            <h2 class="author-section-title">Autres séries</h2>
            <div class="author-collabs">
              <a
                v-for="b in moreSeries" :key="b.url"
                :href="b.url" target="_blank" rel="noopener"
                class="author-collab"
                data-testid="author-other-series"
              >
                <span class="author-collab-name">{{ b.name }} ↗</span>
                <span v-if="b.years" class="author-collab-count">{{ b.years }}</span>
              </a>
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
.author-main { flex: 1; min-width: 0; padding: 20px 20px 40px; }

.author-head { display: flex; align-items: center; gap: 20px; margin-bottom: 28px; }
.author-avatar {
  width: 96px; height: 96px; border-radius: 50%; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  background: var(--vermilion-light); color: var(--vermilion);
  font-family: var(--font-display); font-size: 2rem;
}
.author-head-text { min-width: 0; display: flex; flex-direction: column; gap: 4px; flex: 1; }
.author-head-text .sk-title { width: 260px; max-width: 70%; }
.author-name {
  font-family: var(--font-display); font-weight: 400; text-transform: uppercase;
  font-size: 1.6rem; line-height: 1.15; color: var(--text);
}
.author-role { font-size: 0.9rem; font-weight: 600; color: var(--vermilion); }
.author-stats { display: flex; flex-wrap: wrap; gap: 4px 6px; font-size: 0.82rem; color: var(--muted); }
.author-dot { opacity: 0.6; }
.author-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 8px; }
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
.author-spin { animation: author-spin 0.9s linear infinite; }
@keyframes author-spin { to { transform: rotate(360deg); } }
.author-photo { object-fit: cover; object-position: center 20%; background: var(--light); box-shadow: 0 0 0 1px var(--border); }
.author-native { font-family: var(--font); text-transform: none; font-size: 1rem; color: var(--muted); margin-left: 8px; }
.author-life { font-size: 0.85rem; color: var(--text); display: flex; gap: 6px; flex-wrap: wrap; }

.author-bio { margin: -8px 0 20px; display: flex; flex-direction: column; gap: 8px; }
.author-bio .sk-line { height: 12px; }
.author-bio-text { font-size: 0.9rem; line-height: 1.6; color: var(--text); }
.author-readmore { background: none; border: none; padding: 0; cursor: pointer; font: inherit; font-size: 0.84rem; font-weight: 600; color: var(--vermilion); margin-left: 4px; }
.author-readmore:hover { text-decoration: underline; }
.author-online-hint { font-size: 0.84rem; color: var(--muted); margin: -8px 0 24px; }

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
.info-card-value { font: 700 0.9375rem var(--font); color: var(--text); }
.info-card-sub { font-size: 0.78rem; color: var(--muted); margin-top: 2px; }
.info-card-links { display: flex; flex-wrap: wrap; gap: 4px 12px; }

.author-edit-box {
  background: var(--surface-raised); border-radius: var(--radius); box-shadow: var(--shadow-lg);
  padding: 24px; width: min(620px, calc(100vw - 32px));
  max-height: calc(100vh - 48px); overflow-y: auto;
  display: flex; flex-direction: column; gap: 6px;
}
.author-edit-box .form-label { margin-top: 8px; }
.author-edit-title { font-size: 1rem; font-weight: 700; margin-bottom: 4px; }
.author-edit-row { display: flex; align-items: center; gap: 8px; }
.author-edit-row .form-control { flex: 1; min-width: 0; }
.author-edit-preview { width: 40px; height: 40px; border-radius: 50%; object-fit: cover; flex-shrink: 0; box-shadow: 0 0 0 1px var(--border); }
.author-edit-bio { resize: vertical; min-height: 110px; }
.author-edit-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 12px; }
.author-edit-help { font-size: 0.76rem; color: var(--muted); }
.author-edit-import { display: flex; justify-content: flex-end; margin-top: 8px; }
/* Même bouton que « Récupérer » de la fiche Bedetheque d'un album (MetadataDrawer). */
.btn-bedetheque {
  display: flex; align-items: center; justify-content: center; gap: 6px;
  flex-shrink: 0; white-space: nowrap;
  padding: 0 14px; height: 34px; border-radius: var(--radius-sm); border: none; cursor: pointer;
  background: var(--vermilion-light); color: var(--vermilion);
  font-family: var(--font); font-size: 0.8125rem; font-weight: 600;
  transition: background 0.12s, color 0.12s;
}
.btn-bedetheque:hover:not(:disabled) { background: var(--vermilion); color: #fff; }
.btn-bedetheque:disabled { opacity: 0.5; cursor: default; }
.author-edit-btns { display: flex; gap: 8px; justify-content: flex-end; margin-top: 14px; }

.author-empty { padding: 40px 0; text-align: center; color: var(--muted); font-size: 0.9rem; }
.author-section { margin-bottom: 28px; }
.author-section-title { font-size: 1rem; font-weight: 600; margin-bottom: 12px; }

.author-series-grid {
  display: grid; gap: 14px;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
}
.author-series-card {
  display: flex; flex-direction: column;
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  overflow: hidden; color: var(--text); text-decoration: none;
  box-shadow: var(--shadow-sm);
  transition: box-shadow 0.18s, transform 0.18s;
}
.author-series-card:hover { text-decoration: none; transform: translateY(-2px); box-shadow: 0 0 0 1.5px var(--primary), var(--shadow-lg); }
.author-series-cover { aspect-ratio: 0.71; background: var(--light); }
.author-series-cover img { width: 100%; height: 100%; object-fit: cover; display: block; }
.author-series-placeholder { display: flex; align-items: center; justify-content: center; height: 100%; font-size: 2rem; color: var(--placeholder); }
.author-series-info { padding: 8px 10px; border-top: 1px solid var(--border); }
.author-series-name {
  font-size: 0.8125rem; font-weight: 600; line-height: 1.3;
  overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical;
}
.author-series-role { font-size: 0.74rem; color: var(--vermilion); margin-top: 2px; }
.author-series-count { font-size: 0.74rem; color: var(--muted); }

.author-collabs { display: flex; flex-wrap: wrap; gap: 8px; }
.author-collab {
  display: inline-flex; align-items: baseline; gap: 8px;
  padding: 6px 12px; border-radius: 999px;
  background: var(--surface); border: 1px solid var(--border);
  color: var(--text); text-decoration: none; font-size: 0.82rem;
  transition: border-color 0.15s;
}
.author-collab:hover { border-color: var(--vermilion); text-decoration: none; }
.author-collab-name { font-weight: 600; }
.author-collab-count { font-size: 0.72rem; color: var(--muted); }

@media (max-width: 620px) {
  .author-head { flex-direction: column; align-items: flex-start; gap: 12px; }
  .author-avatar { width: 72px; height: 72px; font-size: 1.5rem; }
  .author-series-grid { grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); }
  .author-edit-grid { grid-template-columns: 1fr; }
}
</style>
