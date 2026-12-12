import { describe, it, expect } from 'vitest'
import { buildPublisherProfile, publisherPath } from '../src/utils/publisherProfile'

const tomes = [
  { id: 1, series_id: 10, series_name: 'Spirou', publisher: 'Dupuis', writer: 'Franquin', penciller: 'Franquin', year: '1955', user_is_read: true },
  { id: 2, series_id: 10, series_name: 'Spirou', publisher: 'dupuis', writer: 'Franquin, Greg', penciller: 'Franquin', year: '1960' },
  { id: 3, series_id: 11, series_name: 'Gaston', publisher: 'Dupuis', writer: 'Franquin', penciller: 'Franquin', year: '1966' },
  { id: 4, series_id: 12, series_name: 'Astérix', publisher: 'Dargaud', writer: 'Goscinny', penciller: 'Uderzo', year: '1961' },
]

describe('buildPublisherProfile', () => {
  it('regroupe séries, albums, années et auteurs de l’éditeur', () => {
    const p = buildPublisherProfile('DUPUIS', tomes, [{ id: 10, name: 'Spirou et Fantasio', cover_url: '/c/10' }])
    expect(p.name).toBe('Dupuis')
    expect(p.albumCount).toBe(3)
    expect(p.readCount).toBe(1)
    expect(p.years).toEqual({ from: 1955, to: 1966 })
    expect(p.series.map(s => s.name)).toEqual(['Spirou et Fantasio', 'Gaston'])
    expect(p.authors[0]).toEqual({ name: 'Franquin', count: 3 })  // une fois par album
    expect(p.authors.find(a => a.name === 'Greg').count).toBe(1)
  })
  it('éditeur absent', () => {
    expect(buildPublisherProfile('Glénat', tomes).albumCount).toBe(0)
  })
  it('chemin de la page', () => {
    expect(publisherPath('Le Lombard')).toBe('/publishers/Le%20Lombard')
  })
})
