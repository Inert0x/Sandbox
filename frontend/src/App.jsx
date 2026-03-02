import KernelInspector from './components/KernelInspector'
import PluginManager from './components/PluginManager'
import ViewportArea from './components/ViewportArea'
import { useWebSocket } from './hooks/useWebSocket'

function App() {
  const { isConnected, kernelState, plugins, events, physicsCommand } = useWebSocket()

  const handleUploadPlugin = async (fileList) => {
    const files = Array.from(fileList ?? [])
    if (files.length === 0) {
      alert('Please select one plugin folder.')
      return
    }

    try {
      const formData = new FormData()
      files.forEach((file) => {
        const relativeName = file.webkitRelativePath || file.name
        formData.append('files', file, relativeName)
      })

      const response = await fetch('/api/plugins/upload', {
        method: 'POST',
        body: formData,
      })
      const result = await response.json()
      if (!response.ok || !result.ok) {
        alert(`Upload failed: ${result.detail || result.error || 'unknown error'}`)
      }
    } catch (e) {
      alert(`Upload failed: ${e.message}`)
    }
  }

  const handleUnloadPlugin = async (pluginId) => {
    try {
      const response = await fetch('/api/plugins/unload', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ plugin_id: pluginId }),
      })
      const result = await response.json()
      if (!response.ok || !result.ok) {
        alert(`Unload failed: ${result.detail || result.error || 'unknown error'}`)
      }
    } catch (e) {
      alert(`Unload failed: ${e.message}`)
    }
  }

  const handleExecute = async (plugin, action, params) => {
    try {
      const response = await fetch('/api/execute', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ plugin, action, params }),
      })
      const result = await response.json()
      if (!response.ok || !result.ok) {
        alert(`Execute failed: ${result.error || result.detail || 'unknown error'}`)
      }
    } catch (e) {
      alert(`Execute failed: ${e.message}`)
    }
  }

  return (
    <div style={styles.app}>
      <header style={styles.header}>
        <div style={styles.logo}>
          <span style={styles.logoIcon}>Sandbox</span>
          <span style={styles.logoText}>AI World</span>
        </div>
        <div style={styles.status}>
          <span
            style={{
              ...styles.statusDot,
              background: isConnected ? '#22c55e' : '#ef4444',
            }}
          />
          <span style={styles.statusText}>{isConnected ? 'Connected' : 'Disconnected'}</span>
        </div>
      </header>

      <main style={styles.main}>
        <aside style={styles.leftPanel}>
          <PluginManager
            plugins={plugins}
            onUploadPlugin={handleUploadPlugin}
            onUnloadPlugin={handleUnloadPlugin}
            onExecute={handleExecute}
          />
        </aside>

        <section style={styles.viewport}>
          <ViewportArea
            viewports={kernelState.viewports}
            plugins={plugins}
            physicsCommand={physicsCommand}
          />
        </section>

        <aside style={styles.rightPanel}>
          <KernelInspector kernelState={kernelState} events={events} />
        </aside>
      </main>
    </div>
  )
}

const styles = {
  app: {
    height: '100%',
    display: 'flex',
    flexDirection: 'column',
  },
  header: {
    height: '48px',
    background: '#18181b',
    borderBottom: '1px solid #27272a',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '0 16px',
  },
  logo: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
  },
  logoIcon: {
    fontSize: '14px',
    fontWeight: 700,
    color: '#f4f4f5',
    letterSpacing: '0.08em',
    textTransform: 'uppercase',
  },
  logoText: {
    fontSize: '13px',
    color: '#a1a1aa',
    letterSpacing: '0.03em',
  },
  status: {
    display: 'flex',
    alignItems: 'center',
    gap: '6px',
  },
  statusDot: {
    width: '8px',
    height: '8px',
    borderRadius: '50%',
  },
  statusText: {
    fontSize: '12px',
    color: '#a1a1aa',
  },
  main: {
    flex: 1,
    display: 'flex',
    overflow: 'hidden',
  },
  leftPanel: {
    width: '320px',
    background: '#1a1a2e',
    borderRight: '1px solid #27272a',
    overflow: 'hidden',
  },
  viewport: {
    flex: 1,
    overflow: 'hidden',
  },
  rightPanel: {
    width: '360px',
    background: '#1a1a2e',
    borderLeft: '1px solid #27272a',
    overflow: 'hidden',
  },
}

export default App
