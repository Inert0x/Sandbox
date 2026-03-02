import { useMemo, useRef, useState } from 'react'

export function PluginManager({ plugins, onUploadPlugin, onUnloadPlugin, onExecute }) {
  const [selectedPluginId, setSelectedPluginId] = useState(null)
  const [actionParams, setActionParams] = useState('{}')
  const folderInputRef = useRef(null)

  const selectedPlugin = useMemo(
    () => plugins.find((p) => p.id === selectedPluginId) ?? null,
    [plugins, selectedPluginId],
  )

  const handleUploadClick = () => {
    folderInputRef.current?.click()
  }

  const handleFolderSelected = (event) => {
    const files = event.target.files
    if (files && files.length > 0) {
      onUploadPlugin(files)
    }
    // Reset so selecting the same folder again still triggers onChange.
    event.target.value = ''
  }

  const handleExecute = (plugin, action) => {
    try {
      const params = JSON.parse(actionParams)
      onExecute(plugin, action, params)
    } catch (_) {
      alert('Params must be valid JSON')
    }
  }

  return (
    <div style={styles.container}>
      <h2 style={styles.title}>Plugin Manager</h2>

      <div style={styles.section}>
        <button onClick={handleUploadClick} style={styles.button}>
          Upload Folder
        </button>
        <input
          ref={folderInputRef}
          type="file"
          multiple
          webkitdirectory=""
          directory=""
          onChange={handleFolderSelected}
          style={styles.hiddenInput}
        />
      </div>

      <div style={styles.section}>
        <h3 style={styles.subtitle}>Loaded Plugins</h3>
        {plugins.length === 0 ? (
          <div style={styles.empty}>No plugins loaded</div>
        ) : (
          <div style={styles.pluginList}>
            {plugins.map((plugin) => (
              <div
                key={plugin.id}
                style={{
                  ...styles.pluginItem,
                  ...(selectedPluginId === plugin.id ? styles.pluginItemActive : {}),
                }}
                onClick={() => setSelectedPluginId(plugin.id)}
              >
                <div style={styles.pluginHeader}>
                  <span style={styles.pluginName}>{plugin.name}</span>
                  <span style={styles.pluginVersion}>v{plugin.version}</span>
                </div>
                <div style={styles.pluginId}>{plugin.id}</div>
                <div style={styles.pluginDesc}>{plugin.description}</div>
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    onUnloadPlugin(plugin.id)
                    if (selectedPluginId === plugin.id) {
                      setSelectedPluginId(null)
                    }
                  }}
                  style={styles.unloadBtn}
                >
                  Unload
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {selectedPlugin && (
        <div style={styles.section}>
          <h3 style={styles.subtitle}>{selectedPlugin.name} Actions</h3>

          <div style={styles.paramSection}>
            <label style={styles.label}>Params (JSON)</label>
            <textarea
              value={actionParams}
              onChange={(e) => setActionParams(e.target.value)}
              style={styles.textarea}
              placeholder='{"key": "value"}'
            />
          </div>

          <div style={styles.actionList}>
            {(selectedPlugin.actions ?? []).map((action) => (
              <div key={action.name} style={styles.actionItem}>
                <div style={styles.actionHeader}>
                  <span style={styles.actionName}>{action.name}</span>
                  <button
                    onClick={() => handleExecute(selectedPlugin.id, action.name)}
                    style={styles.executeBtn}
                  >
                    Execute
                  </button>
                </div>
                <div style={styles.actionDesc}>{action.description}</div>
                {action.example && (
                  <div style={styles.actionExample}>
                    Example params: {JSON.stringify(action.example)}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

const styles = {
  container: {
    height: '100%',
    overflow: 'auto',
    padding: '16px',
  },
  title: {
    fontSize: '18px',
    fontWeight: '600',
    marginBottom: '16px',
    color: '#f4f4f5',
  },
  section: {
    marginBottom: '20px',
  },
  subtitle: {
    fontSize: '14px',
    fontWeight: '500',
    marginBottom: '12px',
    color: '#a1a1aa',
  },
  button: {
    padding: '8px 16px',
    background: '#3b82f6',
    color: 'white',
    border: 'none',
    borderRadius: '6px',
    cursor: 'pointer',
    fontSize: '13px',
    fontWeight: '500',
  },
  hiddenInput: {
    display: 'none',
  },
  empty: {
    color: '#71717a',
    fontSize: '13px',
    padding: '12px',
    textAlign: 'center',
  },
  pluginList: {
    display: 'flex',
    flexDirection: 'column',
    gap: '8px',
  },
  pluginItem: {
    padding: '12px',
    background: '#18181b',
    borderRadius: '8px',
    border: '1px solid #27272a',
    cursor: 'pointer',
    position: 'relative',
    transition: 'border-color 0.2s',
  },
  pluginItemActive: {
    borderColor: '#3b82f6',
  },
  pluginHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: '4px',
  },
  pluginName: {
    fontWeight: '500',
    color: '#f4f4f5',
  },
  pluginVersion: {
    fontSize: '12px',
    color: '#71717a',
  },
  pluginId: {
    fontSize: '12px',
    color: '#a1a1aa',
    fontFamily: 'monospace',
    marginBottom: '4px',
  },
  pluginDesc: {
    fontSize: '12px',
    color: '#71717a',
    paddingRight: '60px',
  },
  unloadBtn: {
    position: 'absolute',
    top: '8px',
    right: '8px',
    padding: '4px 8px',
    background: '#dc2626',
    color: 'white',
    border: 'none',
    borderRadius: '4px',
    cursor: 'pointer',
    fontSize: '11px',
  },
  paramSection: {
    marginBottom: '12px',
  },
  label: {
    display: 'block',
    fontSize: '12px',
    color: '#a1a1aa',
    marginBottom: '6px',
  },
  textarea: {
    width: '100%',
    height: '60px',
    padding: '8px',
    border: '1px solid #3f3f46',
    borderRadius: '6px',
    background: '#18181b',
    color: '#f4f4f5',
    fontSize: '12px',
    fontFamily: 'monospace',
    resize: 'vertical',
    outline: 'none',
  },
  actionList: {
    display: 'flex',
    flexDirection: 'column',
    gap: '8px',
  },
  actionItem: {
    padding: '10px',
    background: '#1f1f23',
    borderRadius: '6px',
    border: '1px solid #27272a',
  },
  actionHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: '6px',
  },
  actionName: {
    fontWeight: '500',
    color: '#22c55e',
    fontFamily: 'monospace',
    fontSize: '13px',
  },
  executeBtn: {
    padding: '4px 12px',
    background: '#22c55e',
    color: 'white',
    border: 'none',
    borderRadius: '4px',
    cursor: 'pointer',
    fontSize: '11px',
    fontWeight: '500',
  },
  actionDesc: {
    fontSize: '12px',
    color: '#a1a1aa',
    marginBottom: '4px',
  },
  actionExample: {
    fontSize: '11px',
    color: '#71717a',
    fontFamily: 'monospace',
    background: '#18181b',
    padding: '4px 8px',
    borderRadius: '4px',
  },
}

export default PluginManager
