import client from './client'

export const favoritesApi = {
  list: () => client.get('/api/favorites'),
  addSeries: (id) => client.put(`/api/favorites/series/${id}`),
  removeSeries: (id) => client.delete(`/api/favorites/series/${id}`),
  addTome: (id) => client.put(`/api/favorites/tomes/${id}`),
  removeTome: (id) => client.delete(`/api/favorites/tomes/${id}`),
  reorderSeries: (ids) => client.patch('/api/favorites/series/order', { series_ids: ids }),
}
