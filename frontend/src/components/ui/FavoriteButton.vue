<script setup>
// Cœur « favori » d'une série ou d'un album (store favorites, propre au compte connecté).
// variant="card" : pastille ronde posée sur une couverture (styles globaux .fav-btn-card dans
// style.css : visible en permanence si favori, sinon seulement au survol de l'élément parent
// portant la classe .fav-host). variant="hero" : bouton aligné sur ceux des fiches.
import { computed, ref } from 'vue'
import SvgIcon from '../SvgIcon.vue'
import Hint from './Hint.vue'
import { useFavoritesStore } from '../../stores/favorites'

const props = defineProps({
  kind: { type: String, required: true, validator: v => v === 'series' || v === 'tome' },
  id: { type: Number, required: true },
  variant: { type: String, default: 'card' },
  // Carte dont le coin haut-gauche est déjà pris par la case de sélection (fiche série).
  besideSelect: { type: Boolean, default: false },
})

const favorites = useFavoritesStore()
const active = computed(() => props.kind === 'series' ? favorites.isSeries(props.id) : favorites.isTome(props.id))
// Petite animation au clic seulement (pas à chaque affichage d'un favori existant).
const pop = ref(false)
function toggle() {
  pop.value = !active.value
  if (props.kind === 'series') favorites.toggleSeries(props.id)
  else favorites.toggleTome(props.id)
}
</script>

<template>
  <Hint :label="active ? 'Retirer des favoris' : 'Ajouter aux favoris'">
    <button
      type="button"
      :class="['fav-btn', `fav-btn-${variant}`, { 'fav-btn-on': active, 'fav-btn-pop': pop, 'fav-btn-beside-select': besideSelect }]"
      :aria-pressed="active"
      data-testid="favorite-btn"
      @click.stop.prevent="toggle"
      @animationend="pop = false"
    >
      <SvgIcon name="heart" class="fav-btn-icon" />
    </button>
  </Hint>
</template>
