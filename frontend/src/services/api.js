const API_BASE_URL = '/api'

export async function fetchApi(endpoint, { signal } = {}) {
  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    signal,
  })

  if (!response.ok) {
    throw new Error(`Server returned status ${response.status}`)
  }

  const result = await response.json()

  if (!result.success) {
    throw new Error(result.message || 'Unknown API error')
  }

  return result.data
}