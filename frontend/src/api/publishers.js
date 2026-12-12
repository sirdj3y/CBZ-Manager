import client from './client'

export const publishersApi = {
  profile: (name) => client.get('/api/publishers/profile', { params: { name } }),
  refresh: (name) => client.post('/api/publishers/profile/refresh', { name }),
  preview: (name, url) => client.post('/api/publishers/profile/preview', { name, url }),
  edit: (payload) => client.put('/api/publishers/profile', payload),
  logos: () => client.get('/api/publishers/logos'),
}
