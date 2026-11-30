import axios from 'axios'
import { useEffect, useState } from 'react'

export const api = axios.create({ baseURL: '/api/v1', timeout: 10000 })
api.interceptors.request.use((config) => {
  const token = sessionStorage.getItem('itdesk-token')
  if (token) config.headers.Authorization = 'Bearer ' + token
  return config
})
api.interceptors.response.use(undefined, (error) => {
  if (error.response?.status === 401 && error.config?.url !== '/auth/login') {
    sessionStorage.removeItem('itdesk-token')
    window.dispatchEvent(new Event('itdesk-session-ended'))
  }
  return Promise.reject(error)
})

export function errorText(error) {
  return error.response?.data?.detail || (error.response ? 'The request could not be completed.' : 'Could not reach the service. Try again.')
}

export function useData(path, revision = 0) {
  const [result, setResult] = useState({ key: null, data: null, error: '' })
  const key = JSON.stringify([path, revision])
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    api.get(path, { signal: controller.signal }).then(({ data }) => {
      setResult({ key, data, error: '' })
    }).catch((error) => {
      if (!controller.signal.aborted) setResult({ key, data: null, error: errorText(error) })
    })
    return () => controller.abort()
  }, [path, key])
  if (!path) return { data: null, error: '', loading: false }
  if (result.key !== key) return { data: null, error: '', loading: true }
  return { ...result, loading: false }
}

export const label = (value) => String(value ?? '').split('_').map((word) => word.charAt(0).toUpperCase() + word.slice(1)).join(' ')
export const roles = { admin: 'Administrator', agent: 'Support agent', employee: 'Employee' }
export const ticketStatuses = ['open', 'assigned', 'in_progress', 'resolved', 'closed']
export const priorities = ['critical', 'high', 'medium', 'low']
export const requestStatuses = ['submitted', 'pending_approval', 'approved', 'in_progress', 'fulfilled', 'rejected']
export const requestCategories = ['software', 'hardware', 'access', 'network', 'other']
export const assetStatuses = ['available', 'assigned', 'under_maintenance', 'retired']
export const dateTime = (value) => value ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)) : '—'
export const shortDate = (value) => value ? new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' }).format(new Date(value)) : '—'
export const initials = (name) => name.split(' ').filter(Boolean).slice(0, 2).map((word) => word[0]).join('').toUpperCase()
