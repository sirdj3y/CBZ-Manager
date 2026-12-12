import { describe, it, expect } from 'vitest'
import { nextLimit, initialLimit, PROGRESSIVE_BATCH } from '../src/utils/progressiveList'

describe('affichage progressif (issue #19)', () => {
  it('ajoute un lot sans dépasser la liste', () => {
    expect(nextLimit(60, 2000)).toBe(120)
    expect(nextLimit(1980, 2000)).toBe(2000)
    expect(nextLimit(60, 10)).toBe(PROGRESSIVE_BATCH)
  })

  it('reprend la longueur mémorisée au retour sur la page', () => {
    const store = new Map([['books', 420]])
    expect(initialLimit('books', 60, store)).toBe(420)
    expect(initialLimit('series', 60, store)).toBe(60)
    store.set('bad', 'x')
    expect(initialLimit('bad', 60, store)).toBe(60)
  })
})
