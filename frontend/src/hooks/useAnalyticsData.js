
import { useEffect, useState } from 'react'
import {
  getOverviewData,
  getRetentionData,
  getFunnelData,
} from '../services/analyticsService.js'

const initialState = {
  data: null,
  loading: true,
  error: null,
}

export default function useAnalyticsData() {
  const [overview, setOverview] = useState(initialState)
  const [retention, setRetention] = useState(initialState)
  const [funnel, setFunnel] = useState(initialState)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller

    async function loadData(fetchFunction, setState, sectionName) {
      try {
        const data = await fetchFunction({ signal })

        if (!signal.aborted) {
          setState({
            data,
            loading: false,
            error: null,
          })
        }
      } catch (error) {
        if (!signal.aborted) {
          console.error(`${sectionName} data request failed:`, error)

          setState({
            data: null,
            loading: false,
            error: error.message || `Unable to load ${sectionName} data`,
          })
        }
      }
    }

    loadData(getOverviewData, setOverview, 'Overview')
    loadData(getRetentionData, setRetention, 'Retention')
    loadData(getFunnelData, setFunnel, 'Funnel')

    return () => {
      controller.abort()
    }
  }, [])

  return {
    overview,
    retention,
    funnel,
  }
}
