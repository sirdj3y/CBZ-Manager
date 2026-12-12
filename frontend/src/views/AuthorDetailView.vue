<script setup>
// Fiche auteur (issue #31) : construite à partir des albums de la bibliothèque (rôles,
// séries, lectures, années, collaborateurs), plus photo, dates et biographie récupérées en
// ligne (Wikipédia, issue #32 ; Bedetheque ensuite, issue #33). Initiales sans photo.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppLayout from '../components/layout/AppLayout.vue'
import SkeletonCards from '../components/ui/SkeletonCards.vue'
import SvgIcon from '../components/SvgIcon.vue'
import AppDialog from '../components/ui/AppDialog.vue'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
} from '@/components/shadcn/dropdown-menu'
import { useTomesStore } from '../stores/tomes'
import { useLibraryStore } from '../stores/library'
import { useAuthStore } from '../stores/auth'
import { useNotificationStore } from '../stores/notifications'
import { authorsApi } from '../api/authors'
import { buildAuthorProfile, authorPath } from '../utils/authorProfile'
import { lifeYears, lifeDetails } from '../utils/authorDates'
import { truncateForReadMore } from '../utils/text'

const route = useRoute()
const router = useRouter()
const tomesStore = useTomesStore()
const library = useLibraryStore()

onMounted(() => {
  if (!tomesStore.loaded && !tomesStore.loading) tomesStore.fetchAllTomes()
})

const requestedName = computed(() => String(route.params.name || ''))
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
const details = computed(() => (found.value ? lifeDetails(online.value) : []))
const bioShort = computed(() => truncateForReadMore(online.value?.bio || '', 420))
const bioTruncated = computed(() => bioShort.value !== (online.value?.bio || ''))
const sourceLabel = computed(() => (online.value?.source === 'bedetheque' ? 'Bedetheque' : 'Wikipédia'))

const menuOpen = ref(false)
const refreshing = ref(false)
async function refreshOnline() {
  refreshing.value = true
  try {
    const { data } = await authorsApi.refresh(profile.value.name)
    online.value = data
    photoBroken.value = false
    notif.success(data.status === 'found' ? 'Fiche actualisée' : 'Aucune fiche trouvée en ligne')
  } catch (e) {
    notif.error(e.response?.data?.detail || "Impossible d'actualiser la fiche")
  } finally {
    refreshing.value = false
  }
}

const sourceDialog = ref(false)
const sourceUrl = ref('')
const savingSource = ref(false)
function openSourceDialog() {
  sourceUrl.value = online.value?.source === 'wikipedia' ? (online.value.source_url || '') : ''
  sourceDialog.value = true
}
async function saveSource(url) {
  savingSource.value = true
  try {
    const { data } = await authorsApi.setSource(profile.value.name, url)
    online.value = data
    photoBroken.value = false
    sourceDialog.value = false
    notif.success(url ? 'Fiche mise à jour' : 'Fiche retirée pour cet auteur')
  } catch (e) {
    notif.error(e.response?.data?.detail || 'Impossible de charger cette page')
  } finally {
    savingSource.value = false
  }
}

const initials = computed(() => profile.value.name
  .split(/[\s-]+/).filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join(''))

const yearsLabel = computed(() => {
  const y = profile.value.years
  if (!y) return ''
  return y.from === y.to ? `Albums parus en ${y.from}` : `Albums parus de ${y.from} à ${y.to}`
})

function seriesRole(s) {
  if (s.writer && s.penciller) return 'Scénario et dessin'
  return s.writer ? 'Scénario' : 'Dessin'
}

function plural(n, word) {
  return `${n} ${word}${n > 1 ? 's' : ''}`
}

function openAlbums() {
  const n = profile.value.name
  router.push({ path: '/books', query: { writer: n, penciller: n } })
}
</script>

<template>
  <AppLayout>
    <main class="author-main">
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
              <span class="author-dot">·</span>
              <span>{{ profile.readCount }} lu{{ profile.readCount > 1 ? 's' : '' }}</span>
              <template v-if="yearsLabel">
                <span class="author-dot">·</span>
                <span>{{ yearsLabel }}</span>
              </template>
            </p>
            <div class="author-actions">
              <button v-if="profile.albumCount" class="btn btn-secondary btn-sm" @click="openAlbums">
                Voir ses albums
              </button>
              <DropdownMenu v-if="canEdit && profile.albumCount" v-model:open="menuOpen" :modal="false">
                <DropdownMenuTrigger as-child>
                  <button class="btn btn-secondary btn-sm author-more-btn" title="Fiche en ligne" aria-label="Fiche en ligne">
                    <SvgIcon name="more-vertical" style="font-size:14px" />
                  </button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="start" class="min-w-[220px]">
                  <DropdownMenuItem :disabled="refreshing" @select="refreshOnline">{{ refreshing ? 'Actualisation…' : 'Actualiser la fiche' }}</DropdownMenuItem>
                  <DropdownMenuItem @select="openSourceDialog">Corriger la source…</DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          </div>
        </header>

        <!-- Biographie (fiche en ligne) -->
        <section v-if="profile.albumCount && onlineLoading" class="author-bio" aria-busy="true">
          <div class="sk sk-line" /><div class="sk sk-line" /><div class="sk sk-line sk-line-short" />
        </section>
        <section v-else-if="found && (online.bio || details.length)" class="author-bio" data-testid="author-bio">
          <p v-if="details.length" class="author-details">{{ details.join(' · ') }}</p>
          <p v-if="online.bio" class="author-bio-text">
            {{ bioExpanded ? online.bio : bioShort }}
            <button v-if="bioTruncated" class="author-readmore" @click="bioExpanded = !bioExpanded">{{ bioExpanded ? 'Réduire' : 'Lire la suite' }}</button>
          </p>
          <p class="author-credits">
            <a v-if="online.source_url" :href="online.source_url" target="_blank" rel="noopener">Source : {{ sourceLabel }}</a>
            <template v-if="online.photo_credit && photoUrl">
              <span class="author-dot">·</span>
              <a v-if="online.photo_source_url" :href="online.photo_source_url" target="_blank" rel="noopener">Photo : {{ online.photo_credit }}</a>
              <span v-else>Photo : {{ online.photo_credit }}</span>
            </template>
          </p>
        </section>
        <p v-else-if="profile.albumCount && online?.status === 'unavailable'" class="author-online-hint">
          Wikipédia ne répond pas pour le moment : la fiche sera cherchée à la prochaine visite.
        </p>
        <p v-else-if="profile.albumCount && online?.status === 'not_found' && canEdit" class="author-online-hint">
          Aucune fiche trouvée en ligne.
          <button class="author-readmore" @click="openSourceDialog">Indiquer une page Wikipédia</button>
        </p>

        <AppDialog v-if="sourceDialog" title="Source de la fiche" @close="sourceDialog = false">
          <form class="author-source-box" @submit.prevent="saveSource(sourceUrl.trim())">
            <p class="author-source-title">Source de la fiche</p>
            <p class="author-source-desc">Adresse de la page Wikipédia de {{ profile.name }}, si celle trouvée n'est pas la bonne.</p>
            <label class="form-label" for="author-source-url">Page Wikipédia</label>
            <input id="author-source-url" v-model="sourceUrl" class="form-control" type="url" placeholder="https://fr.wikipedia.org/wiki/…" autofocus />
            <div class="author-source-btns">
              <button type="button" class="btn btn-ghost btn-sm author-source-none" :disabled="savingSource" @click="saveSource('')">Aucune fiche</button>
              <button type="button" class="btn btn-ghost btn-sm" @click="sourceDialog = false">Annuler</button>
              <button type="submit" class="btn btn-primary btn-sm" :disabled="savingSource || !sourceUrl.trim()">{{ savingSource ? 'Chargement…' : 'Enregistrer' }}</button>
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
                  <p class="author-series-count">{{ plural(s.albums, 'album') }} · {{ s.read }} lu{{ s.read > 1 ? 's' : '' }}</p>
                </div>
              </router-link>
            </div>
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
        </template>
      </template>
    </main>
  </AppLayout>
</template>

<style scoped>
.author-main { flex: 1; padding: 24px 20px 40px; max-width: 1100px; }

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
.author-actions { display: flex; gap: 6px; margin-top: 8px; }
.author-more-btn { padding-left: 8px; padding-right: 8px; }
.author-photo { object-fit: cover; object-position: center 20%; background: var(--light); box-shadow: 0 0 0 1px var(--border); }
.author-native { font-family: var(--font); text-transform: none; font-size: 1rem; color: var(--muted); margin-left: 8px; }
.author-life { font-size: 0.85rem; color: var(--text); display: flex; gap: 6px; flex-wrap: wrap; }

.author-bio { max-width: 760px; margin: -8px 0 28px; display: flex; flex-direction: column; gap: 8px; }
.author-bio .sk-line { height: 12px; }
.author-details { font-size: 0.84rem; color: var(--muted); }
.author-bio-text { font-size: 0.9rem; line-height: 1.6; color: var(--text); }
.author-readmore { background: none; border: none; padding: 0; cursor: pointer; font: inherit; font-size: 0.84rem; font-weight: 600; color: var(--vermilion); margin-left: 4px; }
.author-readmore:hover { text-decoration: underline; }
.author-credits { font-size: 0.74rem; color: var(--muted); display: flex; flex-wrap: wrap; gap: 4px 6px; }
.author-credits a { color: var(--muted); }
.author-credits a:hover { color: var(--text); }
.author-online-hint { font-size: 0.84rem; color: var(--muted); margin: -8px 0 24px; }

.author-source-box {
  background: var(--surface-raised); border-radius: var(--radius); box-shadow: var(--shadow-lg);
  padding: 24px; width: min(480px, calc(100vw - 32px));
}
.author-source-title { font-size: 1rem; font-weight: 700; margin-bottom: 6px; }
.author-source-desc { font-size: 0.84rem; color: var(--muted); margin-bottom: 14px; }
.author-source-btns { display: flex; gap: 8px; justify-content: flex-end; margin-top: 18px; }
.author-source-none { margin-right: auto; }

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
}
</style>
