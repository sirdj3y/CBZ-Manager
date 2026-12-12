<script setup>
import { ref, reactive, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import AppLayout from '../components/layout/AppLayout.vue'
import ContentToolbar from '../components/layout/ContentToolbar.vue'
import SeriesCard from '../components/library/SeriesCard.vue'
import SkeletonCards from '../components/ui/SkeletonCards.vue'
import { useProgressiveList } from '../utils/progressiveList'
import SeriesMetadataModal from '../components/metadata/SeriesMetadataModal.vue'
import SeriesEnrichModal from '../components/metadata/SeriesEnrichModal.vue'
import RenameModal from '../components/rename/RenameModal.vue'
import ConverterModal from '../components/converter/ConverterModal.vue'
import CoverPickerModal from '../components/library/CoverPickerModal.vue'
import { useLibraryStore } from '../stores/library'
import { libraryApi } from '../api/library'
import { tomesApi } from '../api/tomes'
import { useNotificationStore } from '../stores/notifications'
import { useAuthStore } from '../stores/auth'
import { sortTomesByNumber } from '../utils/tomeSort'
import { sortTitle } from '../utils/text'
import AppDialog from '../components/ui/AppDialog.vue'

const library = useLibraryStore()
const notif = useNotificationStore()
const authStore = useAuthStore()
const route = useRoute()

// Reprend les liens Dessinateur/Scénariste/Éditeur/Genre poussés depuis SeriesDetailView.vue
// (ex: router.push('/series?penciller=Uderzo')) — jusqu'ici jamais lus, ces liens ne
// filtraient donc rien (même mécanisme que BooksView.vue).
function syncFromQuery() {
  const q = route.query
  if (q.writer || q.penciller || q.publisher || q.tag || q.genre || q.classification || q.favorites) {
    library.filters = {
      writer: q.writer || '',
      penciller: q.penciller || '',
      publisher: q.publisher || '',
      tag: q.tag || '',
      genre: q.genre || '',
      classification: q.classification || '',
      // Lien « Albums favoris » / « Tout voir » de la section Favoris du menu de gauche.
      favorites: q.favorites === '1',
    }
  }
}
onMounted(syncFromQuery)
watch(() => route.query, syncFromQuery)

const activeLetter = ref('')
const selectedSeries = ref(null)
const showSeriesMeta = ref(false)
const showEnrich = ref(false)
const showRename = ref(false)
const showConverter = ref(false)
const showCoverPicker = ref(false)
const confirmDeleteSeries = ref(null) // series object to delete

// Sélection multiple — cercle sur chaque cover, même mécanique que la page Albums. Les
// cercles ne sont visibles que si "Sélectionner" est activé (bouton en haut à droite) —
// désactiver ce mode vide aussi la sélection en cours.
const selectedIds = reactive(new Set())
const selectMode = ref(false)
const confirmBulkDelete = ref(false)
const bulkDeleting = ref(false)
function toggleSelect(series) {
  if (selectedIds.has(series.id)) selectedIds.delete(series.id)
  else selectedIds.add(series.id)
}
function clearSelection() { selectedIds.clear(); selectMode.value = false }
watch(selectMode, (v) => { if (!v) selectedIds.clear() })

// Échap désélectionne — mais seulement si aucune popup n'est ouverte au-dessus (chacune gère
// déjà son propre Échap pour se refermer en premier, ex. SeriesMetadataModal/RenameModal).
function onSelectionEscape(e) {
  if (e.key !== 'Escape' || !selectedIds.size) return
  // Échap dans un menu, un popover ou une palette shadcn (rendus dans <body>) : il les ferme
  // eux seuls, sans vider la sélection en plus.
  if (e.target?.closest?.('[data-slot$="-content"]')) return
  if (showSeriesMeta.value || showEnrich.value || showRename.value || showConverter.value || showCoverPicker.value || confirmDeleteSeries.value || confirmBulkDelete.value) return
  clearSelection()
}
onMounted(() => window.addEventListener('keydown', onSelectionEscape))
onUnmounted(() => window.removeEventListener('keydown', onSelectionEscape))

async function bulkDelete() {
  bulkDeleting.value = true
  try {
    const { data } = await libraryApi.deleteSeriesBulk([...selectedIds])
    if (data.errors?.length) notif.error(`${data.errors.length} erreur(s) : ${data.errors[0]}`)
    else notif.success(`${data.ok} série(s) supprimée(s)`)
    clearSelection()
    await library.fetchSeries()
  } catch (e) {
    notif.error(e.response?.data?.detail || 'Erreur lors de la suppression')
  } finally {
    bulkDeleting.value = false
    confirmBulkDelete.value = false
  }
}

onMounted(() => {
  if (library.series.length === 0) library.fetchSeries()
})

const filteredSeries = computed(() => {
  let list = library.filteredSeries

  const norm = (s) => sortTitle(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  if (activeLetter.value) {
    if (activeLetter.value === '#') {
      list = list.filter(s => /^[^a-z]/.test(norm(s.name)))
    } else {
      const l = norm(activeLetter.value)
      list = list.filter(s => norm(s.name).startsWith(l))
    }
  }

  return list
})

// Rendu par lots au défilement (issue #19), voir utils/progressiveList.js.
const { items: visibleSeries, hasMore: moreSeries, sentinel: seriesSentinel } = useProgressiveList(filteredSeries, {
  key: 'series',
  resetOn: () => [library.search, activeLetter.value, library.sortBy, library.sortDir, JSON.stringify(library.filters)],
})

async function loadSeriesDetail(series) {
  try {
    const { data } = await libraryApi.getSeriesDetail(series.id)
    selectedSeries.value = data
  } catch {
    selectedSeries.value = { ...series, tomes: [] }
  }
}

async function handleEdit(series) {
  await loadSeriesDetail(series)
  showSeriesMeta.value = true
}

async function handleEnrich(series) {
  await loadSeriesDetail(series)
  showEnrich.value = true
}

async function handleRename(series) {
  await loadSeriesDetail(series)
  showRename.value = true
}

async function handleConvert(series) {
  await loadSeriesDetail(series)
  showConverter.value = true
}

async function handleDownload(series) {
  await loadSeriesDetail(series)
  const ids = sortTomesByNumber(selectedSeries.value.tomes).map(t => t.id)
  if (ids.length) window.location.href = tomesApi.downloadBulkUrl(ids)
}

async function handleSetCover(series) {
  await loadSeriesDetail(series)
  showCoverPicker.value = true
}

async function handleDelete(series) {
  confirmDeleteSeries.value = series
}

async function confirmDelete() {
  if (!confirmDeleteSeries.value) return
  try {
    await libraryApi.deleteSeries(confirmDeleteSeries.value.id)
    library.series = library.series.filter(s => s.id !== confirmDeleteSeries.value.id)
    notif.success('Série supprimée')
  } catch (e) {
    notif.error(e.response?.data?.detail || 'Erreur lors de la suppression')
  } finally {
    confirmDeleteSeries.value = null
  }
}

async function handleToggleHidden(series) {
  const { data } = await libraryApi.toggleSeriesHidden(series.id)
  // Update in-place in the store list
  const s = library.series.find(s => s.id === series.id)
  if (s) s.hidden = data.hidden
  notif.success(data.hidden ? 'Série masquée' : 'Série affichée')
}
</script>

<template>
  <AppLayout>
    <ContentToolbar
      :count="filteredSeries.length"
      active-view="series"
      :active-letter="activeLetter"
      :filter-values="library.filters"
      :selection-active="selectedIds.size > 0"
      v-model:select-mode="selectMode"
      @letter="(l) => activeLetter = l"
      @filter-change="(f) => library.filters = f"
    >
      <template #selection>
        <span class="selection-count">{{ selectedIds.size }} série{{ selectedIds.size > 1 ? 's' : '' }} sélectionnée{{ selectedIds.size > 1 ? 's' : '' }}</span>
        <button v-if="authStore.hasPermission('library.delete')" class="btn btn-secondary btn-sm btn-danger-ghost" @click="confirmBulkDelete = true">Supprimer</button>
        <button class="btn btn-ghost btn-sm selection-cancel" @click="clearSelection">✕ Annuler la sélection</button>
      </template>
    </ContentToolbar>

    <main class="content-area">
      <SkeletonCards v-if="!library.loaded" class="series-grid" :count="24" />

      <div v-else-if="filteredSeries.length === 0 && !library.search && !activeLetter" class="state-box">
        <div class="state-icon">📚</div>
        <p class="state-title">Bibliothèque vide</p>
        <p class="state-desc">Configurez le chemin dans les paramètres et lancez un scan.</p>
      </div>

      <div v-else-if="filteredSeries.length === 0" class="state-box">
        <p class="state-desc">Aucun résultat</p>
      </div>

      <div v-else class="series-grid">
        <SeriesCard
          v-for="s in visibleSeries"
          :key="s.id"
          :series="s"
          :selected="selectedIds.has(s.id)"
          :select-mode="selectMode"
          @edit="handleEdit"
          @enrich="handleEnrich"
          @rename="handleRename"
          @convert="handleConvert"
          @download="handleDownload"
          @set-cover="handleSetCover"
          @toggle-hidden="handleToggleHidden"
          @delete="handleDelete"
          @toggle-select="toggleSelect"
        />
      </div>
      <!-- Sentinelle du rendu par lots (issue #19) : le lot suivant arrive quand elle approche. -->
      <div v-if="library.loaded && moreSeries" ref="seriesSentinel" class="list-sentinel" aria-hidden="true"></div>
    </main>

    <SeriesMetadataModal
      v-if="showSeriesMeta && selectedSeries"
      :series="selectedSeries"
      @close="showSeriesMeta = false"
      @saved="library.fetchSeries()"
      @enrich="showSeriesMeta = false; showEnrich = true"
    />

    <SeriesEnrichModal
      v-if="showEnrich && selectedSeries"
      :series="selectedSeries"
      @close="showEnrich = false"
      @saved="library.fetchSeries()"
    />

    <RenameModal
      v-if="showRename && selectedSeries"
      :tomes="sortTomesByNumber(selectedSeries.tomes)"
      :series-name="selectedSeries.name"
      @close="showRename = false"
      @done="showRename = false"
    />

    <ConverterModal
      v-if="showConverter && selectedSeries"
      :tomes="sortTomesByNumber(selectedSeries.tomes)"
      @close="showConverter = false"
      @done="showConverter = false"
    />

    <CoverPickerModal
      v-if="showCoverPicker && selectedSeries"
      :series="selectedSeries"
      @close="showCoverPicker = false"
      @updated="({ cover_url, cover_tome_id }) => {
        const s = library.series.find(s => s.id === selectedSeries.id)
        if (s) s.cover_url = cover_url
        selectedSeries.cover_tome_id = cover_tome_id
      }"
    />

    <!-- Confirmation suppression série -->
    <AppDialog v-if="confirmDeleteSeries" title="Supprimer la série ?" @close="confirmDeleteSeries = null">
      <div class="confirm-box">
        <p class="confirm-title">Supprimer la série ?</p>
        <p class="confirm-desc">
          <strong>{{ confirmDeleteSeries.name }}</strong> et tous ses fichiers seront supprimés définitivement.
        </p>
        <div class="confirm-btns">
          <button class="btn btn-ghost btn-sm" @click="confirmDeleteSeries = null">Annuler</button>
          <button class="btn btn-danger btn-sm" @click="confirmDelete">Supprimer définitivement</button>
        </div>
      </div>
    </AppDialog>

    <!-- Confirmation suppression en lot -->
    <AppDialog v-if="confirmBulkDelete" :title="`Supprimer ${selectedIds.size} série${selectedIds.size > 1 ? 's' : ''} ?`" @close="confirmBulkDelete = false">
      <div class="confirm-box">
        <p class="confirm-title">Supprimer {{ selectedIds.size }} série{{ selectedIds.size > 1 ? 's' : '' }} ?</p>
        <p class="confirm-desc">Tous leurs fichiers seront supprimés définitivement du disque.</p>
        <div class="confirm-btns">
          <button class="btn btn-ghost btn-sm" @click="confirmBulkDelete = false">Annuler</button>
          <button class="btn btn-danger btn-sm" @click="bulkDelete" :disabled="bulkDeleting">
            {{ bulkDeleting ? 'Suppression…' : 'Supprimer définitivement' }}
          </button>
        </div>
      </div>
    </AppDialog>
  </AppLayout>
</template>

<style scoped>
.selection-count { font-size: 0.82rem; font-weight: 600; color: var(--primary); margin-right: 4px; }
.selection-cancel { margin-left: auto; }
.btn-danger-ghost { color: var(--danger); }
.btn-danger-ghost:hover { background: var(--danger-bg-light); }

.content-area {
  flex: 1;
  padding: 16px 20px;
}

.series-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 14px;
}
@media (min-width: 480px)  { .series-grid { grid-template-columns: repeat(3, 1fr); } }
@media (min-width: 700px)  { .series-grid { grid-template-columns: repeat(4, 1fr); } }
@media (min-width: 960px)  { .series-grid { grid-template-columns: repeat(5, 1fr); } }
@media (min-width: 1200px) { .series-grid { grid-template-columns: repeat(6, 1fr); } }
@media (min-width: 1500px) { .series-grid { grid-template-columns: repeat(8, 1fr); } }
@media (min-width: 1800px) { .series-grid { grid-template-columns: repeat(8, 1fr); } }

.state-box {
  display: flex; flex-direction: column;
  align-items: center; justify-content: center;
  gap: 12px; min-height: 260px; padding: 40px;
}
.state-icon { font-size: 3.5rem; }
.state-title { font-size: 1.1rem; font-weight: 600; }
.state-desc  { font-size: 0.875rem; color: var(--muted); text-align: center; }

@keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.4} }
.state-pulse { font-size: 0.9rem; color: var(--muted); animation: pulse 1.4s ease-in-out infinite; }

.confirm-box {
  background: var(--surface-raised); border-radius: var(--radius); box-shadow: var(--shadow-lg);
  padding: 24px; max-width: 400px; width: 100%;
}
.confirm-title { font-size: 1rem; font-weight: 700; margin-bottom: 8px; }
.confirm-desc { font-size: 0.875rem; color: var(--muted); margin-bottom: 20px; }
.confirm-btns { display: flex; justify-content: flex-end; gap: 8px; }
</style>
