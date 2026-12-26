import { fetchApi } from './api.js'

export function getOverviewData({ signal } = {}) {
  return fetchApi('/overview', { signal })
}

export function getRetentionData({ signal } = {}) {
  return fetchApi('/retention', { signal })
}

export function getFunnelData({ signal } = {}) {
  return fetchApi('/funnel', { signal })
}