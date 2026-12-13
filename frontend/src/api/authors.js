import client from './client'

export const authorsApi = {
  profile: (name) => client.get('/api/authors/profile', { params: { name } }),
  refresh: (name) => client.post('/api/authors/profile/refresh', { name }),
  preview: (name, url) => client.post('/api/authors/profile/preview', { name, url }),
  edit: (payload) => client.put('/api/authors/profile', payload),
  photos: () => client.get('/api/authors/photos'),
  // Menu Scanner › « Mettre à jour les auteurs et éditeurs » (issue #44)
  sync: () => client.post('/api/authors/sync'),
  syncStatus: () => client.get('/api/authors/sync'),
}
