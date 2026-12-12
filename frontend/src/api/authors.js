import client from './client'

export const authorsApi = {
  profile: (name) => client.get('/api/authors/profile', { params: { name } }),
  refresh: (name) => client.post('/api/authors/profile/refresh', { name }),
  setSource: (name, url) => client.put('/api/authors/profile/source', { name, url }),
}
