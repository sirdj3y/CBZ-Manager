import { describe, it, expect } from 'vitest'
import { seriesMetadataPatch, variesAcrossTomes } from '../src/utils/seriesMetadata'

describe('seriesMetadataPatch', () => {
  const original = { Series: 'Spirou', Writer: 'Franquin, Tome', Penciller: 'Franquin, Janry', Publisher: 'Dupuis', LanguageISO: 'fr' }
  it("n'envoie pas les auteurs agrégés quand seul un autre champ change", () => {
    expect(seriesMetadataPatch({ ...original, Publisher: 'Dupuis Éditions' }, original)).toEqual({ Publisher: 'Dupuis Éditions' })
  })
  it('envoie un champ auteur modifié', () => {
    expect(seriesMetadataPatch({ ...original, Writer: 'Franquin' }, original)).toEqual({ Writer: 'Franquin' })
  })
  it('rien si rien ne change, et un champ vidé ne part pas', () => {
    expect(seriesMetadataPatch({ ...original }, original)).toEqual({})
    expect(seriesMetadataPatch({ ...original, Writer: '' }, original)).toEqual({})
  })
})

describe('variesAcrossTomes', () => {
  it('détecte des auteurs différents selon les albums', () => {
    expect(variesAcrossTomes([{ writer: 'Franquin' }, { writer: 'Tome' }], 'writer')).toBe(true)
    expect(variesAcrossTomes([{ writer: 'A, B' }, { writer: 'b, a' }], 'writer')).toBe(false)
    expect(variesAcrossTomes([], 'writer')).toBe(false)
  })
})
