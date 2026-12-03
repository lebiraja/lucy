import { useCallback, useEffect, useRef, useState } from 'react'

export async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  })

  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try {
      const body = await response.json()
      if (body.detail) detail = body.detail
    } catch {
      detail = `Request failed (${response.status})`
    }
    throw new Error(Array.isArray(detail) ? detail.map((item) => item.msg || String(item)).join(', ') : String(detail))
  }

  if (response.status === 204) return null
  return response.json()
}

export function usePolling(path, interval = 10000, enabled = true) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const mounted = useRef(true)

  const refresh = useCallback(async () => {
    if (!path || !enabled) return null
    try {
      const result = await api(path)
      if (mounted.current) {
        setData(result)
        setError('')
        setLoading(false)
      }
      return result
    } catch (err) {
      if (mounted.current) {
        setError(err.message)
        setLoading(false)
      }
      return null
    }
  }, [path, enabled])

  useEffect(() => {
    mounted.current = true
    if (!path || !enabled) return () => { mounted.current = false }
    const initial = setTimeout(refresh, 0)
    const timer = setInterval(refresh, interval)
    return () => {
      mounted.current = false
      clearTimeout(initial)
      clearInterval(timer)
    }
  }, [refresh, interval, path, enabled])

  return { data, error, loading: Boolean(path && enabled) && loading, refresh }
}

export function useLiveLogs(limit = 8) {
  const [logs, setLogs] = useState([])
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    let socket
    let timer
    let closed = false

    const connect = () => {
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      socket = new WebSocket(`${protocol}//${window.location.host}/api/ws/logs`)
      socket.onopen = () => setConnected(true)
      socket.onmessage = (event) => {
        try {
          const message = JSON.parse(event.data)
          if (message.type === 'heartbeat') return
          setLogs((current) => [...current, message].slice(-limit))
        } catch {
          return
        }
      }
      socket.onclose = () => {
        setConnected(false)
        if (!closed) timer = setTimeout(connect, 3000)
      }
      socket.onerror = () => socket.close()
    }

    connect()
    return () => {
      closed = true
      clearTimeout(timer)
      if (socket) socket.close()
    }
  }, [limit])

  return { logs, connected }
}
