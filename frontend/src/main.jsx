import { useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Navigate, NavLink, Outlet, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { Bell, ChartNoAxesCombined, Check, ChevronDown, ClipboardList, Command, Laptop,
  LayoutDashboard, LogOut, Menu, Search, Settings2, ShieldCheck, Ticket, UserRound, X } from 'lucide-react'
import '@fontsource-variable/inter'
import './style.css'
import { api, dateTime, errorText, initials, roles, useData } from './api'
import { Action, Details, Empty, Field, FormError, Heading, Pagination, Panel, Save, Session, State, Toast, Notice, useMutation, useSession } from './ui'
import Dashboard from './dashboard'
import { NewTicket, TicketDetail, Tickets } from './tickets'
import { AssetDetail, AssetForm, NewRequest, Records, RequestDetail } from './records'
import Administration from './admin'

const menu = [
  ['/', 'Overview', LayoutDashboard], ['/tickets', 'Tickets', Ticket], ['/requests', 'Service requests', ClipboardList],
  ['/assets', 'Assets', Laptop], ['/notifications', 'Notifications', Bell],
]
const adminMenu = [['/reports', 'Reports', ChartNoAxesCombined], ['/admin', 'Administration', Settings2]]

function Brand() {
  return <div className="brand"><span><Command size={22} strokeWidth={2.3} /></span><div>IT Desk <b>360</b><small>Service management</small></div></div>
}

function SessionProvider() {
  const [user, setUser] = useState(null)
  const [checking, setChecking] = useState(Boolean(sessionStorage.getItem('itdesk-token')))
  const [sessionError, setSessionError] = useState('')
  const [revision, setRevision] = useState(0)
  const [message, setMessage] = useState('')
  const refresh = useCallback(() => setRevision((value) => value + 1), [])
  const check = useCallback(async () => {
    if (!sessionStorage.getItem('itdesk-token')) {
      setChecking(false)
      return
    }
    setChecking(true)
    setSessionError('')
    try {
      const { data } = await api.get('/auth/me')
      setUser(data)
    } catch (error) {
      if (error.response?.status !== 401) setSessionError(errorText(error))
    } finally {
      setChecking(false)
    }
  }, [])
  useEffect(() => {
    function expire() { setUser(null); setSessionError('') }
    window.addEventListener('itdesk-session-ended', expire)
    check()
    return () => window.removeEventListener('itdesk-session-ended', expire)
  }, [check])
  useEffect(() => {
    if (!message) return
    const timer = setTimeout(() => setMessage(''), 4500)
    return () => clearTimeout(timer)
  }, [message])

  async function login(email, password) {
    const { data } = await api.post('/auth/login', { email, password })
    sessionStorage.setItem('itdesk-token', data.access_token)
    const { data: account } = await api.get('/auth/me')
    setUser(account)
    refresh()
  }
  async function logout() {
    try {
      await api.post('/auth/logout')
    } finally {
      sessionStorage.removeItem('itdesk-token')
      setUser(null)
    }
  }
  return <Session.Provider value={{ user, login, logout, revision, refresh }}>
    <Notice.Provider value={setMessage}>
      {checking || sessionError ? <main className="session-state"><State loading={checking} error={sessionError} retry={check} /></main> : <Outlet />}
      <Toast text={message} close={() => setMessage('')} />
    </Notice.Provider>
  </Session.Provider>
}

function Login() {
  const { user, login } = useSession()
  const location = useLocation()
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const target = location.state?.from || '/'
  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    const form = new FormData(event.currentTarget)
    try {
      await login(form.get('email'), form.get('password'))
      navigate(target, { replace: true })
    } catch (failure) {
      setError(errorText(failure))
    } finally {
      setBusy(false)
    }
  }
  if (user) return <Navigate to={target} replace />
  return <main className="login">
    <section className="login-story">
      <Brand />
      <div className="login-message">
        <span className="login-icon"><ShieldCheck size={27} /></span>
        <h1>One platform.<br />Complete IT service management.</h1>
        <p>Report incidents, request IT services, and keep track of your equipment in one workspace.</p>
      </div>
      <footer>IT Desk 360</footer>
    </section>
    <section className="login-content"><div>
      <h2>Sign in to your workspace</h2><p>Use the email and password provided by your administrator.</p>
      <form className="stack" onSubmit={submit}>
        <Field label="Email address"><input autoComplete="username" type="email" name="email" required placeholder="name@company.com" /></Field>
        <Field label="Password"><input autoComplete="current-password" type="password" name="password" required maxLength={128} placeholder="Enter your password" /></Field>
        <FormError error={error} /><Save busy={busy}>Sign in</Save>
      </form>
    </div></section>
  </main>
}

function nameFor(path) {
  const group = [...menu, ...adminMenu].find(([prefix]) => prefix !== '/' && path.startsWith(prefix))
  return group?.[1] || (path === '/profile' ? 'Profile' : 'Overview')
}

function Layout() {
  const { user, logout, revision } = useSession()
  const location = useLocation()
  const navigate = useNavigate()
  const [drawer, setDrawer] = useState(false)
  const [query, setQuery] = useState('')
  const profile = useRef(null)
  const unread = useData(user ? '/notifications/unread-count' : null, revision).data?.count ?? 0
  function search(event) {
    event.preventDefault()
    const value = query.trim()
    navigate(value ? '/tickets?q=' + encodeURIComponent(value) : '/tickets')
    setQuery('')
  }
  async function signOut() {
    if (profile.current) profile.current.open = false
    try { await logout() } catch { /* Local sign-out still completes if the server is temporarily offline. */ }
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  return <div className="workspace">
    <a href="#main-content" className="skip">Skip to content</a>
    {drawer && <button className="backdrop" type="button" aria-label="Close navigation" onClick={() => setDrawer(false)} />}
    <aside className={drawer ? 'sidebar shown' : 'sidebar'}>
      <Link to="/" className="sidebar-brand" onClick={() => setDrawer(false)}><Brand /></Link>
      <nav aria-label="Main navigation">
        <p>Workspace</p>
        {menu.map(([path, name, Icon]) => <NavLink end={path === '/'} key={path} to={path} onClick={() => setDrawer(false)}>
          <Icon size={18} />{name}{path === '/notifications' && unread > 0 && <span className="nav-count">{unread > 99 ? '99+' : unread}</span>}
        </NavLink>)}
        {user.role === 'admin' && <><p>Management</p>{adminMenu.map(([path, name, Icon]) =>
          <NavLink key={path} to={path} onClick={() => setDrawer(false)}><Icon size={18} />{name}</NavLink>)}</>}
      </nav>
      <div className="sidebar-footer">
        <NavLink to="/profile" onClick={() => setDrawer(false)}><span className="avatar">{initials(user.name)}</span><span><strong>{user.name}</strong><small>{roles[user.role]}</small></span></NavLink>
        <button type="button" aria-label="Sign out" title="Sign out" onClick={signOut}><LogOut size={17} /></button>
      </div>
    </aside>
    <div className="work-area">
      <header className="topbar">
        <button className="icon-button mobile-menu" type="button" aria-label="Open navigation" aria-expanded={drawer} onClick={() => setDrawer(!drawer)}>
          {drawer ? <X size={21} /> : <Menu size={21} />}
        </button>
        <div className="breadcrumb"><span>Workspace</span><i>/</i><strong>{nameFor(location.pathname)}</strong></div>
        <div className="top-actions">
          <form onSubmit={search} className="top-search"><label className="search-field"><Search size={17} />
            <input aria-label="Search all tickets" value={query} maxLength={100} onChange={(e) => setQuery(e.target.value)} placeholder="Search tickets…" /></label></form>
          <Link to="/notifications" className="icon-button bell-button" aria-label={unread ? 'Notifications, ' + unread + ' unread' : 'Notifications'}>
            <Bell size={19} />{!!unread && <i />}</Link>
          <details ref={profile} className="profile-menu">
            <summary aria-label="Account menu"><span className="avatar">{initials(user.name)}</span><ChevronDown size={14} /></summary>
            <div><Link to="/profile" onClick={() => { profile.current.open = false }}><UserRound size={16} />Your profile</Link>
              <button type="button" onClick={signOut}><LogOut size={16} />Sign out</button></div>
          </details>
        </div>
      </header>
      <main id="main-content" className="content" tabIndex={-1}><Outlet /></main>
    </div>
  </div>
}

function AdminOnly() {
  const { user } = useSession()
  return user.role === 'admin' ? <Outlet /> : <Navigate to="/" replace />
}

function NotificationPage() {
  const { revision, refresh } = useSession()
  const [page, setPage] = useState(1)
  const [unread, setUnread] = useState(false)
  const state = useData('/notifications?page=' + page + '&unread=' + unread, revision)
  const badge = useData('/notifications/unread-count', revision)
  const mutation = useMutation()
  const navigate = useNavigate()
  async function open(item) {
    if (!item.read_at) {
      const result = await mutation.run('patch', '/notifications/' + item.id + '/read')
      if (!result.ok) return
      if (unread) setPage(1)
    }
    if (item.link) navigate(item.link)
  }
  async function markAll() {
    const result = await mutation.run('patch', '/notifications/read-all', undefined, 'Notifications marked as read.')
    if (result.ok) setPage(1)
  }
  return <>
    <Heading title="Notifications" description="Updates about your tickets, requests, and service deadlines."
      actions={<Action kind="secondary" icon={Check} disabled={!badge.data?.count || mutation.busy} onClick={markAll}>Mark all as read</Action>} />
    <Panel title="Inbox" action={<label className="checkbox"><input type="checkbox" checked={unread}
      onChange={(e) => { setUnread(e.target.checked); setPage(1) }} />Unread only</label>}>
      <FormError error={mutation.error} />
      <State {...state} retry={refresh}>{state.data && <>
        {state.data.items.length ? <ul className="activity-list inbox">{state.data.items.map((item) => <li key={item.id}>
          <span className={'metric-icon ' + (item.read_at ? 'neutral' : 'indigo')}><Bell size={18} /></span>
          <div>{item.link || !item.read_at ? <button className="text-button" type="button" disabled={mutation.busy} onClick={() => open(item)}>
            <strong>{item.title}</strong></button> : <strong>{item.title}</strong>}
            <p>{item.message}</p></div><small>{dateTime(item.created_at)}</small>
          {!item.read_at && <Action kind="ghost" icon={Check} aria-label="Mark as read" disabled={mutation.busy}
            onClick={async () => {
              const result = await mutation.run('patch', '/notifications/' + item.id + '/read')
              if (result.ok && unread) setPage(1)
            }} />}
        </li>)}</ul> : <Empty text="You’re all caught up." />}
        <Pagination data={state.data} onChange={setPage} />
      </>}</State>
    </Panel>
  </>
}

function Profile() {
  const { user } = useSession()
  return <>
    <Heading title="Your profile" description="Account details and workspace access." />
    <Panel title={user.name} subtitle={roles[user.role]} className="form-panel">
      <Details values={[[ 'Email address', user.email], ['Department', user.department || '—'],
        ['Role', roles[user.role]], ['Support teams', user.teams.map((team) => team.name).join(', ') || '—']]} />
    </Panel>
  </>
}

function App() {
  return <BrowserRouter><Routes><Route element={<SessionProvider />}>
    <Route path="/login" element={<Login />} />
    <Route element={<Layout />}>
      <Route index element={<Dashboard />} />
      <Route path="tickets" element={<Tickets />} />
      <Route path="tickets/new" element={<NewTicket />} />
      <Route path="tickets/:id" element={<TicketDetail />} />
      <Route path="requests" element={<Records key="requests" type="requests" />} />
      <Route path="requests/new" element={<NewRequest />} />
      <Route path="requests/:id" element={<RequestDetail />} />
      <Route path="assets" element={<Records key="assets" type="assets" />} />
      <Route path="assets/:id" element={<AssetDetail />} />
      <Route path="notifications" element={<NotificationPage />} />
      <Route path="profile" element={<Profile />} />
      <Route element={<AdminOnly />}>
        <Route path="assets/new" element={<AssetForm />} />
        <Route path="assets/:id/edit" element={<AssetForm editing />} />
        <Route path="reports" element={<Dashboard report />} />
        <Route path="admin/:section?" element={<Administration />} />
      </Route>
      <Route path="*" element={<Heading title="Page not found" actions={<Action to="/">Back to overview</Action>} />} />
    </Route>
  </Route></Routes></BrowserRouter>
}

createRoot(document.getElementById('root')).render(<App />)
