import { describe, it, expect } from 'vitest'
import { buildAuthorProfile, splitNames, authorPath } from '../src/utils/authorProfile'
import { authorNameKey, mergeImports, importSources, otherSeries } from '../src/utils/authorProfile'

const tomes = [
  { id: 1, series_id: 10, series_name: 'Astérix', writer: 'René Goscinny', penciller: 'Albert Uderzo', year: '1961', user_is_read: true },
  { id: 2, series_id: 10, series_name: 'Astérix', writer: 'René Goscinny', penciller: 'Albert Uderzo', year: '1977', user_is_read: false },
  { id: 3, series_id: 10, series_name: 'Astérix', writer: 'Albert Uderzo', penciller: 'albert uderzo', year: '1980' },
  { id: 4, series_id: 20, series_name: 'Oumpah-Pah', writer: 'Goscinny, René', penciller: 'Uderzo', year: '1961' },
  { id: 5, series_id: 30, series_name: 'Lucky Luke', writer: 'René Goscinny', penciller: 'Morris', year: '1957', user_is_read: true },
]

describe('authorProfile', () => {
  it('découpe les noms multiples', () => {
    expect(splitNames(' A , B,,C ')).toEqual(['A', 'B', 'C'])
    expect(authorPath('Jean Van Hamme')).toBe('/authors/Jean%20Van%20Hamme')
  })

  it('rôles, séries, lectures et années', () => {
    const p = buildAuthorProfile('ALBERT UDERZO', tomes, [{ id: 10, name: 'Astérix', cover_url: '/c/10' }])
    expect(p.name).toBe('Albert Uderzo')
    expect(p.albumCount).toBe(3)
    expect(p.roleLabel).toBe('Scénariste et dessinateur')
    expect(p.readCount).toBe(1)
    expect(p.years).toEqual({ from: 1961, to: 1980 })
    expect(p.series).toEqual([{ id: 10, name: 'Astérix', cover_url: '/c/10', writer: true, penciller: true, albums: 3, read: 1 }])
  })

  it('collaborateurs comptés une fois par album, sans soi-même', () => {
    const p = buildAuthorProfile('René Goscinny', tomes)
    expect(p.roleLabel).toBe('Scénariste')
    expect(p.collaborators).toEqual([{ name: 'Albert Uderzo', count: 2 }, { name: 'Morris', count: 1 }])
  })

  it('auteur absent', () => {
    const p = buildAuthorProfile('Personne', tomes)
    expect(p.albumCount).toBe(0)
    expect(p.years).toBeNull()
    expect(p.name).toBe('Personne')
  })
})

describe('authorNameKey', () => {
  it('ignore casse, accents et espaces comme le serveur', () => {
    expect(authorNameKey('  Gérard   CALVI ')).toBe('gerard calvi')
    expect(authorNameKey('Hergé')).toBe(authorNameKey('herge'))
    expect(authorNameKey('')).toBe('')
  })
})

describe('mergeImports', () => {
  it('garde la première valeur non vide de chaque champ', () => {
    const wiki = { bio: 'Bio Wikipédia', birth_date: '1955-04-05', photo_link: '' }
    const bdt = { bio: 'Bio Bedetheque', birth_date: '1955', photo_link: 'https://bdt/photo.jpg', country: 'Japon' }
    expect(mergeImports([wiki, bdt], ['bio', 'birth_date', 'photo_link', 'country', 'death_date'])).toEqual({
      bio: 'Bio Wikipédia', birth_date: '1955-04-05', photo_link: 'https://bdt/photo.jpg', country: 'Japon',
    })
  })
  it('ignore une source absente', () => {
    expect(mergeImports([null, { bio: 'x' }], ['bio'])).toEqual({ bio: 'x' })
  })
})

describe('importSources', () => {
  it('lit Bedetheque avant Wikipédia, et seulement les liens renseignés', () => {
    expect(importSources({ wikipedia_url: ' https://fr.wikipedia.org/wiki/X ', bedetheque_url: 'https://www.bedetheque.com/auteur-1-BD-X.html' }))
      .toEqual([['Bedetheque', 'https://www.bedetheque.com/auteur-1-BD-X.html'], ['Wikipédia', 'https://fr.wikipedia.org/wiki/X']])
    expect(importSources({ wikipedia_url: 'https://fr.wikipedia.org/wiki/X', bedetheque_url: '' }))
      .toEqual([['Wikipédia', 'https://fr.wikipedia.org/wiki/X']])
  })
})

describe('otherSeries', () => {
  it('écarte les séries de la bibliothèque (identifiant Bedetheque ou nom)', () => {
    const biblio = [
      { name: 'Lou !', url: 'https://www.bedetheque.com/serie-1-BD-Lou.html', from: '2004', to: '2016' },
      { name: "L'Atelier Mastodonte", url: 'https://www.bedetheque.com/serie-38875-BD-Atelier-Mastodonte.html', from: '2013', to: '2019' },
      { name: 'Axolot', url: 'https://www.bedetheque.com/serie-44720-BD-Axolot.html', from: '2015', to: null },
    ]
    const series = [
      { name: 'Lou ! (édition locale)', bedetheque_url: 'https://www.bedetheque.com/serie-1-BD-Lou__10000.html' },
      { name: "l'atelier mastodonte", bedetheque_url: null },
    ]
    expect(otherSeries(biblio, series)).toEqual([{ ...biblio[2], years: '2015' }])
    expect(otherSeries(biblio.slice(1, 2), [])[0].years).toBe('2013 à 2019')
  })
})
