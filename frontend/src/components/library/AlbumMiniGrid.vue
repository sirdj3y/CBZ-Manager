<script setup>
// Albums d'un auteur ou d'un éditeur (issue #38), sous la liste des séries : couverture,
// titre, série et numéro, triés par série puis par numéro.
import { computed } from 'vue'

const props = defineProps({ albums: { type: Array, required: true } })

const sorted = computed(() => [...props.albums].sort((a, b) =>
  (a.series_name || '').localeCompare(b.series_name || '')
  || (parseFloat(a.number) || 0) - (parseFloat(b.number) || 0)
  || (a.title || a.filename || '').localeCompare(b.title || b.filename || '')))

function subtitle(t) {
  return [t.series_name, t.number ? `T${t.number}` : ''].filter(Boolean).join(' · ')
}
</script>

<template>
  <div class="album-mini-grid">
    <router-link v-for="t in sorted" :key="t.id" :to="`/tomes/${t.id}`" class="album-mini" data-testid="profile-album">
      <div class="album-mini-cover">
        <img v-if="t.cover_url" :src="t.cover_url" :alt="t.title || t.filename" loading="lazy" />
        <span v-else class="album-mini-placeholder">📖</span>
      </div>
      <div class="album-mini-info">
        <p class="album-mini-title">{{ t.title || t.filename }}</p>
        <p class="album-mini-sub">{{ subtitle(t) }}</p>
      </div>
    </router-link>
  </div>
</template>

<style scoped>
.album-mini-grid { display: grid; gap: 12px; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); }
.album-mini {
  display: flex; flex-direction: column;
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  overflow: hidden; color: var(--text); text-decoration: none; box-shadow: var(--shadow-sm);
  transition: box-shadow 0.18s, transform 0.18s;
}
.album-mini:hover { text-decoration: none; transform: translateY(-2px); box-shadow: 0 0 0 1.5px var(--primary), var(--shadow-lg); }
.album-mini-cover { aspect-ratio: 0.71; background: var(--light); }
.album-mini-cover img { width: 100%; height: 100%; object-fit: cover; display: block; }
.album-mini-placeholder { display: flex; align-items: center; justify-content: center; height: 100%; font-size: 1.6rem; color: var(--placeholder); }
.album-mini-info { padding: 6px 8px; border-top: 1px solid var(--border); }
.album-mini-title {
  font-size: 0.76rem; font-weight: 600; line-height: 1.3;
  overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical;
}
.album-mini-sub { font-size: 0.7rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
@media (max-width: 620px) {
  .album-mini-grid { grid-template-columns: repeat(auto-fill, minmax(100px, 1fr)); gap: 10px; }
}
</style>
