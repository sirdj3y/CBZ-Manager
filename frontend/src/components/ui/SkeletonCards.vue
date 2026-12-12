<script setup>
// Cartes grisées affichées pendant un chargement (issue #18), à la place d'un simple
// « Chargement… » : la page prend tout de suite sa forme finale. Le composant ne pose
// pas sa propre grille : le parent lui passe sa classe (series-grid, books-grid…), dont
// le CSS scoped s'applique aussi à la racine d'un composant enfant, pour garder
// exactement les mêmes colonnes que les vraies cartes.
defineProps({
  count: { type: Number, default: 12 },
  lines: { type: Number, default: 2 },
})
</script>

<template>
  <div class="sk-cards" role="status" aria-live="polite" aria-busy="true" data-testid="skeleton">
    <span class="sk-sr">Chargement…</span>
    <div v-for="i in count" :key="i" class="sk-card" aria-hidden="true">
      <div class="sk sk-cover"></div>
      <div class="sk-card-info">
        <div class="sk sk-line"></div>
        <div v-if="lines > 1" class="sk sk-line sk-line-short"></div>
      </div>
    </div>
  </div>
</template>
