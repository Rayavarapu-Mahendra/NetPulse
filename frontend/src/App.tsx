import { useEffect, useState, type FormEvent } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Bell,
  Check,
  CircleHelp,
  Clock3,
  Cpu,
  MapPin,
  Network,
  Plus,
  RefreshCw,
  Router,
  Search,
  Server,
  ShieldCheck,
  X,
} from 'lucide-react'
import { API_BASE_URL, api, type Device, type DeviceCreate } from './api/client'
import './App.css'

type DeviceFilter = 'all' | 'online' | 'offline'

const emptyDeviceForm: DeviceCreate = {
  device_id: '',
  name: '',
  device_type: 'router',
  ip_address: '',
  status: 'online',
  location: '',
}

function deviceIcon(type: Device['device_type']) {
  if (type === 'server') return <Server size={17} />
  if (type === 'switch') return <Network size={17} />
  return <Router size={17} />
}

function displayTime(value: string) {
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(new Date(value))
}

function App() {
  const [devices, setDevices] = useState<Device[]>([])
  const [alerts, setAlerts] = useState<{ device_id: string; message: string; timestamp: string }[]>([])
  const [apiOnline, setApiOnline] = useState(false)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [reloadKey, setReloadKey] = useState(0)
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)
  const [errorMessage, setErrorMessage] = useState('')
  const [notice, setNotice] = useState('')
  const [filter, setFilter] = useState<DeviceFilter>('all')
  const [query, setQuery] = useState('')
  const [dialogOpen, setDialogOpen] = useState(false)
  const [form, setForm] = useState<DeviceCreate>(emptyDeviceForm)
  const [formError, setFormError] = useState('')
  const [creating, setCreating] = useState(false)
  const [updatingDevice, setUpdatingDevice] = useState('')

  useEffect(() => {
    let cancelled = false

    async function loadDashboard() {
      try {
        const [health, deviceList, alertList] = await Promise.all([
          api.health(),
          api.listDevices(),
          api.listAlerts(),
        ])
        if (cancelled) return
        setApiOnline(health.status === 'ok')
        setDevices(deviceList)
        setAlerts(alertList)
        setErrorMessage('')
        setLastUpdated(new Date())
      } catch (error) {
        if (cancelled) return
        setApiOnline(false)
        setErrorMessage(error instanceof Error ? error.message : 'Could not reach the API')
      } finally {
        if (!cancelled) {
          setLoading(false)
          setRefreshing(false)
        }
      }
    }

    void loadDashboard()
    return () => {
      cancelled = true
    }
  }, [reloadKey])

  useEffect(() => {
    const intervalId = window.setInterval(() => setReloadKey((key) => key + 1), 30_000)
    return () => window.clearInterval(intervalId)
  }, [])

  const onlineCount = devices.filter((device) => device.status === 'online').length
  const offlineCount = devices.length - onlineCount
  const filteredDevices = devices.filter((device) => {
    const matchesStatus = filter === 'all' || device.status === filter
    const searchable = `${device.name} ${device.device_id} ${device.ip_address} ${device.location ?? ''}`
    return matchesStatus && searchable.toLowerCase().includes(query.toLowerCase())
  })

  function refreshDashboard() {
    setRefreshing(true)
    setReloadKey((key) => key + 1)
  }

  async function submitDevice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setCreating(true)
    setFormError('')
    setNotice('')
    try {
      await api.createDevice({
        ...form,
        location: form.location?.trim() || null,
      })
      setForm(emptyDeviceForm)
      setDialogOpen(false)
      setNotice(`${form.device_id} added to the fleet`)
      refreshDashboard()
    } catch (error) {
      setFormError(error instanceof Error ? error.message : 'Could not add device')
    } finally {
      setCreating(false)
    }
  }

  async function toggleDevice(device: Device) {
    const nextStatus = device.status === 'online' ? 'offline' : 'online'
    setUpdatingDevice(device.device_id)
    setNotice('')
    try {
      await api.updateStatus(device.device_id, nextStatus)
      setNotice(`${device.device_id} marked ${nextStatus}`)
      refreshDashboard()
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : 'Could not update device status')
    } finally {
      setUpdatingDevice('')
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#overview" aria-label="NetPulse overview">
          <span className="brand-symbol"><Activity size={19} strokeWidth={2.5} /></span>
          <span className="brand-name">netpulse<span>.</span></span>
        </a>

        <div className="workspace-switcher">
          <span className="workspace-mark">N</span>
          <span className="workspace-copy"><strong>Northstar IT</strong><small>Operations workspace</small></span>
          <span className="workspace-menu" aria-hidden="true">•••</span>
        </div>

        <nav className="side-nav" aria-label="Main navigation">
          <p className="nav-caption">MONITOR</p>
          <a className="nav-link active" href="#overview"><Activity size={17} />Overview</a>
          <a className="nav-link" href="#devices"><Router size={17} />Devices<span className="nav-count">{devices.length}</span></a>
          <a className="nav-link" href="#alerts"><Bell size={17} />Alerts{alerts.length > 0 && <span className="nav-count alert-count">{alerts.length}</span>}</a>
        </nav>

        <div className="sidebar-bottom">
          <a className="help-link" href={`${API_BASE_URL}/docs`} target="_blank" rel="noreferrer">
            <CircleHelp size={17} /> API documentation <ArrowUpRight size={14} />
          </a>
          <div className="workspace-user">
            <span className="user-avatar">MK</span>
            <span className="workspace-copy"><strong>Monitoring team</strong><small>NetPulse workspace</small></span>
            <span className="user-presence" title="Workspace active" />
          </div>
        </div>
      </aside>

      <main className="main-area" id="overview">
        <header className="topbar">
          <div className="breadcrumbs"><span>Operations</span><span className="crumb-slash">/</span><strong>Overview</strong></div>
          <div className="topbar-actions">
            <span className={`api-status ${apiOnline ? 'is-online' : 'is-offline'}`}>
              <span className="status-dot" />{apiOnline ? 'API connected' : loading ? 'Connecting' : 'API unavailable'}
            </span>
            <a className="docs-button" href={`${API_BASE_URL}/docs`} target="_blank" rel="noreferrer" aria-label="Open API docs">
              <ArrowUpRight size={16} />
            </a>
            <span className="topbar-avatar">MK</span>
          </div>
        </header>

        <div className="page-content">
          <section className="page-heading">
            <div>
              <p className="eyebrow"><span className="eyebrow-line" />NETWORK OPERATIONS</p>
              <h1>Network overview</h1>
              <p className="page-subtitle">A clear read on your connected infrastructure.</p>
            </div>
            <div className="heading-actions">
              <span className="updated-label">{lastUpdated ? `Updated ${lastUpdated.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}` : 'Awaiting first sync'}</span>
              <button className={`icon-button refresh-button ${refreshing ? 'is-spinning' : ''}`} onClick={refreshDashboard} title="Refresh dashboard" aria-label="Refresh dashboard" disabled={refreshing}>
                <RefreshCw size={17} />
              </button>
              <button className="primary-button" onClick={() => { setFormError(''); setDialogOpen(true) }}>
                <Plus size={17} /> Add device
              </button>
            </div>
          </section>

          {errorMessage && (
            <div className="error-banner" role="alert">
              <AlertTriangle size={17} />
              <span>{errorMessage}</span>
              <button className="banner-action" onClick={refreshDashboard}>Retry</button>
            </div>
          )}
          {notice && <div className="success-banner" role="status"><Check size={16} />{notice}<button className="dismiss-notice" onClick={() => setNotice('')} aria-label="Dismiss message"><X size={15} /></button></div>}

          <section className="summary-grid" aria-label="Fleet summary">
            <article className="summary-panel fleet-panel">
              <div className="panel-heading">
                <div><p className="panel-kicker">FLEET HEALTH</p><h2>Device status</h2></div>
                <span className="live-label"><span className="live-pulse" />LIVE</span>
              </div>
              <div className="fleet-content">
                <div className="fleet-ring" style={{ '--online-share': devices.length ? `${(onlineCount / devices.length) * 100}%` : '0%' } as React.CSSProperties}>
                  <div className="ring-center"><strong>{loading ? '—' : devices.length}</strong><span>DEVICES</span></div>
                </div>
                <div className="fleet-stats">
                  <div className="fleet-stat"><span className="legend-dot online-dot" /><span>Online</span><strong>{loading ? '—' : onlineCount}</strong><small>{devices.length ? `${Math.round((onlineCount / devices.length) * 100)}% of fleet` : 'No devices yet'}</small></div>
                  <div className="fleet-stat"><span className="legend-dot offline-dot" /><span>Offline</span><strong>{loading ? '—' : offlineCount}</strong><small>{offlineCount ? 'Needs attention' : 'All systems nominal'}</small></div>
                </div>
              </div>
              <div className="panel-footer"><ShieldCheck size={15} /><span>{apiOnline ? 'Monitoring is active' : 'Waiting for API connection'}</span><span className="footer-separator" /><span>Refreshes every 30 sec</span></div>
            </article>

            <article className="summary-panel signal-panel">
              <div className="signal-topline"><span className="signal-icon"><Activity size={18} /></span><span className="signal-period">CURRENT SNAPSHOT</span></div>
              <p className="signal-title">Your network,<br /><em>at a glance.</em></p>
              <div className="signal-bottom"><span><span className="signal-indicator" />{apiOnline ? 'All services responding' : 'Check API connection'}</span><span className="signal-value">{apiOnline ? '01' : '--'}</span></div>
              <div className="signal-grid" aria-hidden="true" />
            </article>

            <article className="summary-panel alert-summary">
              <div className="panel-heading">
                <div><p className="panel-kicker">RECENT EVENTS</p><h2>Alert activity</h2></div>
                <a className="text-link" href="#alerts">View all <ArrowUpRight size={14} /></a>
              </div>
              <div className="alert-count-block"><strong>{loading ? '—' : alerts.length}</strong><span>total alerts</span></div>
              <div className="alert-trend"><span className="trend-mark"><ArrowDownRight size={15} /></span><span>{alerts.length ? 'Latest transitions recorded' : 'No transitions recorded yet'}</span></div>
              <div className="alert-bars" aria-hidden="true"><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /></div>
              <div className="chart-caption"><span>EARLIER</span><span>NOW</span></div>
            </article>
          </section>

          <section className="content-grid">
            <section className="data-panel devices-panel" id="devices">
              <div className="section-heading">
                <div><p className="panel-kicker">INFRASTRUCTURE</p><h2>Devices <span className="heading-count">{devices.length}</span></h2></div>
                <label className="search-box"><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search devices" aria-label="Search devices" /></label>
              </div>
              <div className="table-toolbar">
                <div className="filter-tabs" role="group" aria-label="Filter devices">
                  {(['all', 'online', 'offline'] as const).map((value) => (
                    <button className={filter === value ? 'filter-tab selected' : 'filter-tab'} key={value} onClick={() => setFilter(value)}>
                      {value[0].toUpperCase() + value.slice(1)}{value === 'all' ? ` (${devices.length})` : value === 'online' ? ` (${onlineCount})` : ` (${offlineCount})`}
                    </button>
                  ))}
                </div>
                <span className="table-hint"><Clock3 size={14} /> Status updates are stored live</span>
              </div>

              <div className="table-wrap">
                <table>
                  <thead><tr><th>DEVICE</th><th>TYPE</th><th>IP ADDRESS</th><th>LOCATION</th><th>STATUS</th><th><span className="sr-only">Actions</span></th></tr></thead>
                  <tbody>
                    {loading && devices.length === 0 ? (
                      <tr><td className="table-message" colSpan={6}><span className="loading-mark" />Loading device inventory…</td></tr>
                    ) : filteredDevices.length === 0 ? (
                      <tr><td className="table-message empty-message" colSpan={6}>
                        <span className="empty-glyph"><Cpu size={21} /></span>
                        <strong>{devices.length ? 'No matching devices' : 'Your fleet is ready'}</strong>
                        <span>{devices.length ? 'Try another search or status filter.' : 'Register a device to start monitoring your network.'}</span>
                        {!devices.length && <button className="text-link" onClick={() => setDialogOpen(true)}>Add your first device <Plus size={14} /></button>}
                      </td></tr>
                    ) : filteredDevices.map((device) => (
                      <tr key={device.device_id}>
                        <td><div className="device-cell"><span className={`device-type-icon type-${device.device_type}`}>{deviceIcon(device.device_type)}</span><span className="device-name-wrap"><strong>{device.name}</strong><small>{device.device_id}</small></span></div></td>
                        <td><span className="type-label">{device.device_type}</span></td>
                        <td className="mono-cell">{device.ip_address}</td>
                        <td><span className="location-cell">{device.location ? <><MapPin size={13} />{device.location}</> : <span className="muted-dash">—</span>}</span></td>
                        <td><span className={`status-pill ${device.status}`}><span className="status-dot" />{device.status}</span></td>
                        <td className="action-cell"><button className="row-action" disabled={updatingDevice === device.device_id} onClick={() => void toggleDevice(device)} title={`Mark ${device.status === 'online' ? 'offline' : 'online'}`} aria-label={`Mark ${device.device_id} ${device.status === 'online' ? 'offline' : 'online'}`}>
                          {updatingDevice === device.device_id ? <RefreshCw size={15} className="is-spinning" /> : device.status === 'online' ? <ArrowDownRight size={15} /> : <ArrowUpRight size={15} />}
                        </button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="table-footer"><span>Showing {filteredDevices.length} of {devices.length} devices</span><span>Inventory syncs automatically</span></div>
            </section>

            <section className="data-panel events-panel" id="alerts">
              <div className="section-heading events-heading">
                <div><p className="panel-kicker">SIGNAL LOG</p><h2>Recent alerts</h2></div>
                <span className="event-total">{alerts.length.toString().padStart(2, '0')}</span>
              </div>
              <div className="event-list">
                {alerts.length === 0 ? (
                  <div className="event-empty"><span className="event-empty-icon"><Bell size={18} /></span><strong>Quiet network</strong><span>Offline transitions will appear here.</span></div>
                ) : alerts.slice().reverse().slice(0, 6).map((alert, index) => (
                  <article className="event-item" key={`${alert.device_id}-${alert.timestamp}-${index}`}>
                    <span className="event-marker"><AlertTriangle size={15} /></span>
                    <div className="event-copy"><strong>{alert.device_id} went offline</strong><p>{alert.message}</p><time dateTime={alert.timestamp}>{displayTime(alert.timestamp)}</time></div>
                    <span className="event-severity">ALERT</span>
                  </article>
                ))}
              </div>
              <div className="events-footer"><span className="event-footer-dot" />Events are generated on status transitions</div>
            </section>
          </section>

          <footer className="page-footer"><span>NETPULSE <span className="footer-version">v1.1.0</span></span><span>Network visibility for your team.</span><span className="footer-connection"><span className={`status-dot ${apiOnline ? '' : 'offline-dot'}`} />{apiOnline ? 'Connected to API' : 'Disconnected'}</span></footer>
        </div>
      </main>

      {dialogOpen && (
        <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.currentTarget === event.target) setDialogOpen(false) }}>
          <section className="device-dialog" role="dialog" aria-modal="true" aria-labelledby="dialog-title">
            <div className="dialog-heading"><div><p className="panel-kicker">FLEET INVENTORY</p><h2 id="dialog-title">Add a device</h2></div><button className="icon-button" onClick={() => setDialogOpen(false)} aria-label="Close dialog"><X size={18} /></button></div>
            <p className="dialog-intro">Register a network device to include it in monitoring.</p>
            <form onSubmit={(event) => void submitDevice(event)}>
              <label>Device name<input required maxLength={255} value={form.name} onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))} placeholder="e.g. Branch Router" /></label>
              <div className="form-row">
                <label>Device ID<input required maxLength={64} value={form.device_id} onChange={(event) => setForm((current) => ({ ...current, device_id: event.target.value }))} placeholder="e.g. RTR-101" /></label>
                <label>Type<select value={form.device_type} onChange={(event) => setForm((current) => ({ ...current, device_type: event.target.value as DeviceCreate['device_type'] }))}><option value="router">Router</option><option value="switch">Switch</option><option value="server">Server</option></select></label>
              </div>
              <div className="form-row">
                <label>IPv4 address<input required inputMode="decimal" pattern="(?:[0-9]{1,3}\.){3}[0-9]{1,3}" value={form.ip_address} onChange={(event) => setForm((current) => ({ ...current, ip_address: event.target.value }))} placeholder="192.168.10.1" /></label>
                <label>Location <span className="optional-label">OPTIONAL</span><input maxLength={255} value={form.location ?? ''} onChange={(event) => setForm((current) => ({ ...current, location: event.target.value }))} placeholder="e.g. Building A" /></label>
              </div>
              {formError && <p className="form-error" role="alert"><AlertTriangle size={15} />{formError}</p>}
              <div className="dialog-actions"><button type="button" className="secondary-button" onClick={() => setDialogOpen(false)}>Cancel</button><button type="submit" className="primary-button" disabled={creating}>{creating ? <RefreshCw size={16} className="is-spinning" /> : <Plus size={16} />}{creating ? 'Adding…' : 'Add device'}</button></div>
            </form>
          </section>
        </div>
      )}
    </div>
  )
}

export default App
