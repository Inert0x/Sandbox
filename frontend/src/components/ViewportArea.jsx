import { useEffect, useRef } from 'react'

export function ViewportArea({ viewports, plugins, physicsCommand }) {
  const pluginVersions = new Map((plugins ?? []).map((plugin) => [plugin.id, plugin.version]))

  if (!viewports || viewports.length === 0) {
    return (
      <div style={styles.container}>
        <div style={styles.empty}>
          <div style={styles.emptyIcon}>No Viewports</div>
          <div style={styles.emptyText}>No renderer output yet</div>
          <div style={styles.emptyHint}>Load a plugin with a renderer to see live HTML output here.</div>
        </div>
      </div>
    )
  }

  return (
    <div style={styles.container}>
      <div style={styles.viewportGrid}>
        {viewports.map((viewport) => (
          <ViewportPanel
            key={viewport.viewport_id}
            viewport={viewport}
            version={pluginVersions.get(viewport.plugin_id) ?? 'unknown'}
            physicsCommand={viewport.plugin_id === 'physics' ? physicsCommand : null}
          />
        ))}
      </div>
    </div>
  )
}

function ViewportPanel({ viewport, version, physicsCommand }) {
  const iframeRef = useRef(null)

  useEffect(() => {
    if (!physicsCommand?.cmd) {
      return
    }
    const targetWindow = iframeRef.current?.contentWindow
    if (!targetWindow) {
      return
    }
    targetWindow.postMessage(physicsCommand.cmd, '*')
  }, [physicsCommand])

  const iframeDoc = `<!DOCTYPE html>
<html>
<head>
  <style>
    * { margin: 0; padding: 0; box-sizing: border-box; }
    html, body { height: 100%; }
    body {
      background: transparent;
      overflow: hidden;
      display: flex;
      align-items: center;
      justify-content: center;
    }
  </style>
</head>
<body>${viewport.html || ''}</body>
</html>`

  return (
    <div style={styles.viewportPanel}>
      <div style={styles.viewportHeader}>
        <span style={styles.viewportId}>{viewport.viewport_id}</span>
        <span style={styles.viewportPlugin}>
          {viewport.plugin_id} v{version}
        </span>
      </div>
      <div style={styles.viewportContent}>
        <iframe
          ref={iframeRef}
          style={styles.iframe}
          srcDoc={iframeDoc}
          sandbox="allow-scripts"
          title={viewport.viewport_id}
        />
      </div>
    </div>
  )
}

const styles = {
  container: {
    height: '100%',
    display: 'flex',
    flexDirection: 'column',
    background: '#0f0f1a',
  },
  empty: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    color: '#52525b',
    textAlign: 'center',
    padding: '24px',
  },
  emptyIcon: {
    fontSize: '20px',
    marginBottom: '12px',
    color: '#71717a',
    fontWeight: 700,
    letterSpacing: '0.06em',
    textTransform: 'uppercase',
  },
  emptyText: {
    fontSize: '16px',
    fontWeight: '500',
    marginBottom: '8px',
  },
  emptyHint: {
    fontSize: '13px',
    color: '#3f3f46',
    maxWidth: '360px',
  },
  viewportGrid: {
    flex: 1,
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(400px, 1fr))',
    gap: '16px',
    padding: '16px',
    overflow: 'auto',
  },
  viewportPanel: {
    display: 'flex',
    flexDirection: 'column',
    background: '#18181b',
    borderRadius: '12px',
    border: '1px solid #27272a',
    overflow: 'hidden',
  },
  viewportHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '10px 14px',
    background: '#1f1f23',
    borderBottom: '1px solid #27272a',
  },
  viewportId: {
    fontSize: '13px',
    fontWeight: '500',
    color: '#f4f4f5',
  },
  viewportPlugin: {
    fontSize: '11px',
    color: '#71717a',
    fontFamily: 'monospace',
    background: '#27272a',
    padding: '2px 8px',
    borderRadius: '4px',
  },
  viewportContent: {
    flex: 1,
    minHeight: '300px',
    position: 'relative',
  },
  iframe: {
    position: 'absolute',
    top: 0,
    left: 0,
    width: '100%',
    height: '100%',
    border: 'none',
    background: 'transparent',
  },
}

export default ViewportArea
