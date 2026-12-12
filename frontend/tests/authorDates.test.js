import { describe, it, expect } from 'vitest'
import { formatPartialDate, ageAt, lifeYears, lifeDetails } from '../src/utils/authorDates'

const toriyama = { birth_date: '1955-04-05', death_date: '2024-03-01', birth_place: 'Kiyosu', country: 'Japon', gender: 'm' }

describe('authorDates', () => {
  it('dates partielles', () => {
    expect(formatPartialDate('2024-03-01')).toBe('1er mars 2024')
    expect(formatPartialDate('1955-04')).toBe('avril 1955')
    expect(formatPartialDate('1955')).toBe('1955')
    expect(formatPartialDate(null)).toBe('')
  })

  it('âge exact seulement', () => {
    expect(ageAt('1955-04-05', '2024-03-01')).toBe(68)
    expect(ageAt('1955-04-05', '2024-04-05')).toBe(69)
    expect(ageAt('1955', '2024-03-01')).toBeNull()
  })

  it('lignes de vie', () => {
    expect(lifeYears(toriyama)).toBe('1955 – 2024')
    expect(lifeYears({ birth_date: '1970-01-01', gender: 'f' })).toBe('Née en 1970')
    expect(lifeDetails(toriyama)).toEqual(['Né le 5 avril 1955 à Kiyosu (Japon)', 'Mort le 1er mars 2024, à 68 ans'])
    expect(lifeDetails({ birth_date: '1980-06-15', gender: 'f' }, new Date(2026, 11, 12))).toEqual(['Née le 15 juin 1980, 46 ans'])
    expect(lifeDetails({ birth_date: '1931' })).toEqual(['Né en 1931'])
  })
})
