import { useState } from 'react'

export function KernelInspector({ kernelState, events }) {
  const [activeTab, setActiveTab] = useState('objects')

  const tabs = [
    { id: 'objects', label: 'Objects', count: kernelState.objects?.length || 0 },
    { id: 'frames', label: 'Frames', count: kernelState.frames?.length || 0 },
    { id: 'envvars', label: 'Env Vars', count: kernelState.envvars?.length || 0 },
    { id: 'events', label: 'Events', count: events?.length || 0 },
  ]

  return (
    <div style={styles.container}>
      <h2 style={styles.title}>Kernel Inspector</h2>

      <div style={styles.tabs}>
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            style={{
              ...styles.tab,
              ...(activeTab === tab.id ? styles.tabActive : {}),
            }}
          >
            {tab.label}
            <span style={styles.tabCount}>{tab.count}</span>
          </button>
        ))}
      </div>

      <div style={styles.content}>
        {activeTab === 'objects' && <ObjectsPanel objects={kernelState.objects} />}
        {activeTab === 'frames' && <FramesPanel frames={kernelState.frames} />}
        {activeTab === 'envvars' && <EnvVarsPanel envvars={kernelState.envvars} />}
        {activeTab === 'events' && <EventsPanel events={events} />}
      </div>
    </div>
  )
}

function ObjectsPanel({ objects }) {
  const [expanded, setExpanded] = useState({})

  if (!objects || objects.length === 0) {
    return <div style={styles.empty}>No objects</div>
  }

  return (
    <div style={styles.list}>
      {objects.map((obj) => (
        <div key={obj.id} style={styles.item}>
          <div
            style={styles.itemHeader}
            onClick={() => setExpanded((prev) => ({ ...prev, [obj.id]: !prev[obj.id] }))}
          >
            <span style={styles.expandIcon}>{expanded[obj.id] ? '▼' : '▶'}</span>
            <span style={styles.itemType}>{obj.type}</span>
            <span style={styles.itemId}>{obj.id}</span>
          </div>
          {expanded[obj.id] && (
            <div style={styles.itemDetail}>
              <div style={styles.detailRow}>
                <span style={styles.detailKey}>frame_id:</span>
                <span style={styles.detailValue}>{obj.frame_id}</span>
              </div>
              <div style={styles.detailRow}>
                <span style={styles.detailKey}>position:</span>
                <span style={styles.detailValue}>{JSON.stringify(obj.position)}</span>
              </div>
              <div style={styles.detailRow}>
                <span style={styles.detailKey}>state:</span>
                <pre style={styles.detailPre}>{JSON.stringify(obj.state, null, 2)}</pre>
              </div>
              <div style={styles.detailRow}>
                <span style={styles.detailKey}>tags:</span>
                <span style={styles.detailValue}>{obj.tags?.join(', ') || 'none'}</span>
              </div>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

function FramesPanel({ frames }) {
  if (!frames || frames.length === 0) {
    return <div style={styles.empty}>No frames</div>
  }

  return (
    <div style={styles.list}>
      {frames.map((frame) => (
        <div key={frame.id} style={styles.item}>
          <div style={styles.frameHeader}>
            <span style={styles.frameId}>{frame.id}</span>
            <span style={styles.frameType}>{frame.type}</span>
          </div>
          <div style={styles.frameDetail}>
            <span style={styles.detailKey}>owner:</span>
            <span style={styles.detailValue}>{frame.plugin_owner}</span>
          </div>
          {frame.meta && Object.keys(frame.meta).length > 0 && (
            <pre style={styles.frameMeta}>{JSON.stringify(frame.meta, null, 2)}</pre>
          )}
        </div>
      ))}
    </div>
  )
}

function EnvVarsPanel({ envvars }) {
  if (!envvars || envvars.length === 0) {
    return <div style={styles.empty}>No env vars</div>
  }

  return (
    <div style={styles.list}>
      {envvars.map((ev) => (
        <div key={ev.descriptor.key} style={styles.item}>
          <div style={styles.envvarHeader}>
            <span style={styles.envvarKey}>{ev.descriptor.key}</span>
            <span style={styles.envvarValue}>"{ev.value}"</span>
          </div>
          <div style={styles.envvarDesc}>{ev.descriptor.description || 'No description'}</div>
          <div style={styles.envvarMeta}>
            owner: {ev.descriptor.owner} | readable: {ev.descriptor.readable?.join(', ')} | writable:{' '}
            {ev.descriptor.writable?.join(', ')}
          </div>
        </div>
      ))}
    </div>
  )
}

function EventsPanel({ events }) {
  if (!events || events.length === 0) {
    return <div style={styles.empty}>No events</div>
  }

  return (
    <div style={styles.list}>
      {events.map((event, idx) => (
        <div key={event.id || idx} style={styles.eventItem}>
          <div style={styles.eventHeader}>
            <span style={styles.eventName}>{event.name}</span>
            <span style={styles.eventTime}>{new Date(event.ts).toLocaleTimeString()}</span>
          </div>
          {event.data && <pre style={styles.eventData}>{JSON.stringify(event.data, null, 2)}</pre>}
        </div>
      ))}
    </div>
  )
}

const styles = {
  container: {
    height: '100%',
    display: 'flex',
    flexDirection: 'column',
    overflow: 'hidden',
  },
  title: {
    fontSize: '18px',
    fontWeight: '600',
    padding: '16px',
    color: '#f4f4f5',
    borderBottom: '1px solid #27272a',
  },
  tabs: {
    display: 'flex',
    borderBottom: '1px solid #27272a',
  },
  tab: {
    flex: 1,
    padding: '10px 8px',
    background: 'transparent',
    border: 'none',
    color: '#71717a',
    fontSize: '12px',
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: '6px',
  },
  tabActive: {
    color: '#3b82f6',
    borderBottom: '2px solid #3b82f6',
  },
  tabCount: {
    background: '#27272a',
    padding: '1px 6px',
    borderRadius: '10px',
    fontSize: '10px',
  },
  content: {
    flex: 1,
    overflow: 'auto',
    padding: '12px',
  },
  empty: {
    color: '#52525b',
    textAlign: 'center',
    padding: '20px',
    fontSize: '13px',
  },
  list: {
    display: 'flex',
    flexDirection: 'column',
    gap: '8px',
  },
  item: {
    background: '#18181b',
    borderRadius: '6px',
    border: '1px solid #27272a',
    overflow: 'hidden',
  },
  itemHeader: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    padding: '10px',
    cursor: 'pointer',
  },
  expandIcon: {
    fontSize: '10px',
    color: '#52525b',
    width: '12px',
  },
  itemType: {
    color: '#22c55e',
    fontFamily: 'monospace',
    fontSize: '12px',
  },
  itemId: {
    color: '#71717a',
    fontFamily: 'monospace',
    fontSize: '11px',
    marginLeft: 'auto',
    maxWidth: '150px',
    overflow: 'hidden',
    textOverflow: 'ellipsis',
  },
  itemDetail: {
    padding: '10px',
    background: '#1f1f23',
    borderTop: '1px solid #27272a',
  },
  detailRow: {
    marginBottom: '6px',
    fontSize: '12px',
  },
  detailKey: {
    color: '#a1a1aa',
    marginRight: '8px',
  },
  detailValue: {
    color: '#f4f4f5',
    fontFamily: 'monospace',
  },
  detailPre: {
    margin: '4px 0 0 0',
    padding: '8px',
    background: '#18181b',
    borderRadius: '4px',
    fontSize: '11px',
    color: '#f4f4f5',
    overflow: 'auto',
    maxHeight: '150px',
  },
  frameHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '10px',
  },
  frameId: {
    color: '#f4f4f5',
    fontFamily: 'monospace',
    fontSize: '13px',
  },
  frameType: {
    color: '#8b5cf6',
    fontSize: '11px',
    background: '#27272a',
    padding: '2px 8px',
    borderRadius: '4px',
  },
  frameDetail: {
    padding: '0 10px 10px',
    fontSize: '12px',
  },
  frameMeta: {
    margin: '0 10px 10px',
    padding: '8px',
    background: '#1f1f23',
    borderRadius: '4px',
    fontSize: '11px',
    color: '#a1a1aa',
  },
  envvarHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '10px',
  },
  envvarKey: {
    color: '#f59e0b',
    fontFamily: 'monospace',
    fontSize: '12px',
  },
  envvarValue: {
    color: '#22c55e',
    fontFamily: 'monospace',
    fontSize: '12px',
  },
  envvarDesc: {
    padding: '0 10px 6px',
    color: '#a1a1aa',
    fontSize: '11px',
  },
  envvarMeta: {
    padding: '6px 10px 10px',
    color: '#52525b',
    fontSize: '10px',
    borderTop: '1px solid #27272a',
  },
  eventItem: {
    background: '#18181b',
    borderRadius: '6px',
    padding: '10px',
    border: '1px solid #27272a',
  },
  eventHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: '6px',
  },
  eventName: {
    color: '#3b82f6',
    fontFamily: 'monospace',
    fontSize: '12px',
  },
  eventTime: {
    color: '#52525b',
    fontSize: '10px',
  },
  eventData: {
    margin: 0,
    padding: '8px',
    background: '#1f1f23',
    borderRadius: '4px',
    fontSize: '10px',
    color: '#a1a1aa',
    overflow: 'auto',
    maxHeight: '100px',
  },
}

export default KernelInspector
