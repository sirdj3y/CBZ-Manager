<script setup>
// Fiche auteur (issue #31) : construite à partir des albums de la bibliothèque (rôles,
// séries, lectures, années, collaborateurs). Photo, dates et biographie viendront de
// Wikipédia puis de Bedetheque (issues #32, #33) ; en attendant, initiales à la place de la photo.
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppLayout from '../components/layout/AppLayout.vue'
import SkeletonCards from '../components/ui/SkeletonCards.vue'
import { useTomesStore } from '../stores/tomes'
import { useLibraryStore } from '../stores/library'
import { buildAuthorProfile, authorPath } from '../utils/authorProfile'

const route = useRoute()
const router = useRouter()
const tomesStore = useTomesStore()
const library = useLibraryStore()

onMounted(() => {
  if (!tomesStore.loaded && !tomesStore.loading) tomesStore.fetchAllTomes()
})

const requestedName = computed(() => String(route.params.name || ''))
const profile = computed(() => buildAuthorProfile(requestedName.value, tomesStore.tomes, library.series))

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
          <div class="author-avatar" aria-hidden="true">{{ initials }}</div>
          <div class="author-head-text">
            <h1 class="author-name">{{ profile.name }}</h1>
            <p v-if="profile.roleLabel" class="author-role">{{ profile.roleLabel }}</p>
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
            <button v-if="profile.albumCount" class="btn btn-secondary btn-sm author-albums-btn" @click="openAlbums">
              Voir ses albums
            </button>
          </div>
        </header>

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
.author-albums-btn { align-self: flex-start; margin-top: 8px; }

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
