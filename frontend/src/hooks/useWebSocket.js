import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

/**
 * Manage realtime sync with the backend websocket.
 */
export function useWebSocket(url) {
  const [isConnected, setIsConnected] = useState(false)
  const [lastMessage, setLastMessage] = useState(null)
  const [kernelState, setKernelState] = useState({
    frames: [],
    objects: [],
    envvars: [],
    viewports: [],
  })
  const [plugins, setPlugins] = useState([])
  const [events, setEvents] = useState([])
  const [physicsCommand, setPhysicsCommand] = useState(null)

  const wsRef = useRef(null)
  const reconnectTimeoutRef = useRef(null)
  const wsUrl = useMemo(() => {
    if (url) {
      return url
    }
    if (import.meta.env.DEV) {
      // In dev, connect directly to backend to avoid Vite ws proxy instability.
      const devOverride = import.meta.env.VITE_WS_URL
      if (devOverride) {
        return devOverride
      }
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      return `${protocol}//${window.location.hostname}:8000/ws`
    }
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    return `${protocol}//${window.location.host}/ws`
  }, [url])

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      return
    }

    const ws = new WebSocket(wsUrl)
    wsRef.current = ws

    ws.onopen = () => {
      setIsConnected(true)
    }

    ws.onclose = () => {
      setIsConnected(false)
      reconnectTimeoutRef.current = setTimeout(connect, 3000)
    }

    ws.onerror = (error) => {
      console.error('[WS] error', error)
    }

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data)
        setLastMessage(msg)

        switch (msg.type) {
          case 'kernel:state':
            setKernelState(msg.data)
            break

          case 'plugins:list':
            setPlugins(msg.data.plugins ?? [])
            break

          case 'plugin:loaded':
          case 'plugin:unloaded':
            ws.send(JSON.stringify({ type: 'get_plugins' }))
            ws.send(JSON.stringify({ type: 'get_state' }))
            break

          case 'renderer:update':
            // Kernel event broadcasts are wrapped as { id, name, data, ts }.
            // Support both wrapped and direct payloads.
            {
              const payload = msg.data?.data ?? msg.data ?? {}
              const viewportId = payload.viewport_id
              const html = payload.html
              if (!viewportId) {
                ws.send(JSON.stringify({ type: 'get_state' }))
                break
              }
              setKernelState((prev) => ({
                ...prev,
                viewports: prev.viewports.map((v) =>
                  v.viewport_id === viewportId ? { ...v, html: html ?? v.html } : v,
                ),
              }))
            }
            // Keep a state refresh as fallback for out-of-order messages.
            ws.send(JSON.stringify({ type: 'get_state' }))
            break

          case 'sandbox:object_created':
          case 'sandbox:object_updated':
          case 'sandbox:object_destroyed':
          case 'sandbox:envvar_changed':
            ws.send(JSON.stringify({ type: 'get_state' }))
            break

          case 'physics:command':
            {
              const cmd = msg.data?.data?.cmd ?? msg.data?.cmd ?? null
              if (cmd?.type) {
                setPhysicsCommand({
                  id: msg.data?.id ?? `${Date.now()}`,
                  cmd,
                })
              }
              if (msg.data?.name) {
                setEvents((prev) => [msg.data, ...prev.slice(0, 99)])
              }
            }
            break

          default:
            if (msg.data?.name) {
              setEvents((prev) => [msg.data, ...prev.slice(0, 99)])
            }
            break
        }
      } catch (e) {
        console.error('[WS] parse error', e)
      }
    }
  }, [wsUrl])

  const disconnect = useCallback(() => {
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current)
    }
    if (wsRef.current) {
      wsRef.current.close()
      wsRef.current = null
    }
  }, [])

  const send = useCallback((data) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(data))
    }
  }, [])

  const execute = useCallback(
    (plugin, action, params = {}) => {
      send({ type: 'execute', plugin, action, params })
    },
    [send],
  )

  useEffect(() => {
    connect()
    return () => disconnect()
  }, [connect, disconnect])

  return {
    isConnected,
    lastMessage,
    kernelState,
    plugins,
    events,
    physicsCommand,
    send,
    execute,
    reconnect: connect,
  }
}

export default useWebSocket
