import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { ChevronLeft, PackagePlus, Plus } from 'lucide-react'
import { assetStatuses, dateTime, label, requestCategories, requestStatuses, shortDate, useData } from './api'
import { Action, Badge, Details, Empty, Field, FilterSearch, FormError, Heading, Pagination, Panel, Save, Select, State, Table, useMutation, useSession } from './ui'

const requests = [
  ['Request', (row) => <Link className="record-link" to={'/requests/' + row.id}><strong>{row.title}</strong><small>{row.number}</small></Link>],
  ['Category', (row) => label(row.category)], ['Status', (row) => <Badge value={row.status} />],
  ['Approval', (row) => <Badge value={row.approval_status} />],
  ['Support team', (row) => row.team?.name ?? '—'], ['Submitted', (row) => shortDate(row.created_at)],
]
const assets = [
  ['Asset', (row) => <Link className="record-link" to={'/assets/' + row.id}><strong>{row.name}</strong><small>{row.serial_number}</small></Link>],
  ['Type', (row) => row.asset_type], ['Manufacturer', (row) => row.manufacturer],
  ['Status', (row) => <Badge value={row.status} />], ['Warranty expiry', (row) => row.warranty_expiry ?? '—'],
]

export function Records({ type }) {
  const request = type === 'requests'
  const { user, revision, refresh } = useSession()
  const [params, setParams] = useSearchParams()
  const state = useData((request ? '/service-requests' : '/assets') + '?' + params, revision)
  function filter(key, value) {
    setParams((previous) => {
      const next = new URLSearchParams(previous)
      if (key !== 'page') next.delete('page')
      if (value) next.set(key, value)
      else next.delete(key)
      return next
    }, { replace: key === 'q' })
  }
  const title = request ? 'Service requests' : 'Assets'
  return <>
    <Heading title={title} description={request ? 'Submit and track requests for equipment, software, and access.'
      : user.role === 'admin' ? 'Manage inventory, warranty dates, and equipment assignments.' : 'Review equipment currently assigned to you.'}
      actions={request ? <Action to="/requests/new" icon={Plus}>New request</Action>
        : user.role === 'admin' && <Action to="/assets/new" icon={PackagePlus}>Register asset</Action>} />
    <Panel>
      <div className="filters">
        <FilterSearch value={params.get('q') || ''} onChange={(value) => filter('q', value)}
          placeholder={request ? 'Search requests…' : 'Search assets…'} />
        <Select aria-label="Status" empty="All statuses" value={params.get('status') || ''}
          onChange={(e) => filter('status', e.target.value)} options={request ? requestStatuses : assetStatuses} />
        {request && <Select aria-label="Category" empty="All categories" value={params.get('category') || ''}
          onChange={(e) => filter('category', e.target.value)} options={requestCategories} />}
      </div>
      <State {...state} retry={refresh}>{state.data && <>
        <Table rows={state.data.items} columns={request ? requests : assets}
          empty={request ? 'No requests match these filters.' : 'No assets match these filters.'} />
        <Pagination data={state.data} onChange={(page) => filter('page', page)} />
      </>}</State>
    </Panel>
  </>
}

export function NewRequest() {
  const navigate = useNavigate()
  const mutation = useMutation()
  async function submit(event) {
    event.preventDefault()
    const data = Object.fromEntries(new FormData(event.currentTarget))
    const result = await mutation.run('post', '/service-requests', data, 'Service request submitted.')
    if (result.ok) navigate('/requests/' + result.data.id)
  }
  return <>
    <Action kind="ghost" to="/requests" icon={ChevronLeft}>Service requests</Action>
    <Heading title="New service request" description="Request software, equipment, or account access." />
    <Panel title="Request details" className="form-panel"><form className="form-grid" onSubmit={submit}>
      <Field label="Title" wide><input required name="title" minLength={3} maxLength={160} placeholder="Example: Install the approved PDF editor" /></Field>
      <Field label="Category" wide><Select required name="category" empty="Select category" options={requestCategories} /></Field>
      <Field label="Description" wide hint="Include why you need this and any relevant deadlines.">
        <textarea required name="description" rows={6} maxLength={8000} /></Field>
      <div className="form-actions wide"><FormError error={mutation.error} /><Action kind="secondary" to="/requests">Cancel</Action>
        <Save busy={mutation.busy}>Submit request</Save></div>
    </form></Panel>
  </>
}

function RequestActions({ request }) {
  const { user, revision, refresh } = useSession()
  const admin = user.role === 'admin'
  const teams = useData(admin ? '/admin/teams' : null, revision)
  const [status, setStatus] = useState('')
  const mutation = useMutation()
  const options = {
    submitted: request.approval_status === 'pending' ? ['pending_approval'] : ['in_progress'],
    pending_approval: ['approved', 'rejected'],
    approved: ['in_progress'],
    in_progress: ['fulfilled'],
  }[request.status] || []
  const statuses = options.filter((option) => admin || ['in_progress', 'fulfilled'].includes(option))
  const onTeam = user.role === 'agent' && user.teams.some((team) => team.id === request.team?.id)
  if (!options.length || (!admin && (!onTeam || !statuses.length))) return null
  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    if (status === 'rejected' && !window.confirm('Reject this service request?')) return
    await mutation.run('patch', '/service-requests/' + request.id, {
      status: status || request.status, team_id: Number(form.get('team')) || undefined,
      rejection_reason: form.get('reason') || undefined,
    }, 'Service request updated.')
  }
  return <Panel title="Request actions">
    <State {...teams} retry={refresh}><form className="panel-body stack" onSubmit={submit}>
      {admin && <Field label="Support team"><Select name="team" empty="Keep current team" options={teams.data || []}
        defaultValue={request.team?.id || ''} /></Field>}
      <Field label="Change status"><Select name="status" empty="Keep current status" options={statuses} required={!admin}
        value={status} onChange={(event) => setStatus(event.target.value)} /></Field>
      {status === 'rejected' && <Field label="Rejection reason"><textarea name="reason" required rows={3} maxLength={500} /></Field>}
      <FormError error={mutation.error} /><Save busy={mutation.busy}>Update request</Save>
    </form></State>
  </Panel>
}

export function RequestDetail() {
  const { id } = useParams()
  const { revision, refresh } = useSession()
  const state = useData('/service-requests/' + id, revision)
  const record = state.data
  return <>
    <Action kind="ghost" icon={ChevronLeft} to="/requests">Service requests</Action>
    <State {...state} retry={refresh}>{record && <>
      <Heading title={record.title} description={record.number + ' · Requested by ' + record.requester.name}
        actions={<Badge value={record.status} />} />
      <div className="detail-grid">
        <div className="stack">
          <Panel title="Description"><p className="panel-copy prose-text">{record.description}</p></Panel>
          {record.rejection_reason && <Panel title="Rejection reason"><p className="panel-copy prose-text">{record.rejection_reason}</p></Panel>}
        </div>
        <div className="stack">
          <Panel title="Request information"><Details values={[
            ['Category', label(record.category)], ['Approval', <Badge value={record.approval_status} />],
            ['Support team', record.team?.name], ['Submitted', dateTime(record.created_at)],
            ['Last updated', dateTime(record.updated_at)], ['Completed', dateTime(record.completed_at)],
          ]} /></Panel>
          <RequestActions key={record.id + ':' + record.updated_at} request={record} />
        </div>
      </div>
    </>}</State>
  </>
}

export function AssetForm({ editing = false }) {
  const { id } = useParams()
  const navigate = useNavigate()
  const { revision, refresh } = useSession()
  const employees = useData('/admin/users', revision)
  const existing = useData(editing ? '/assets/' + id : null, revision)
  const mutation = useMutation()
  const asset = existing.data
  async function submit(event) {
    event.preventDefault()
    const data = Object.fromEntries(new FormData(event.currentTarget))
    data.employee_id = Number(data.employee_id) || null
    data.purchase_date ||= null
    data.warranty_expiry ||= null
    if (data.status === 'retired' && asset?.status !== 'retired' && !window.confirm('Mark this asset as retired?')) return
    const result = await mutation.run(editing ? 'put' : 'post', editing ? '/assets/' + id : '/assets', data,
      editing ? 'Asset updated.' : 'Asset registered.')
    if (result.ok) navigate('/assets/' + result.data.id)
  }
  return <>
    <Action kind="ghost" icon={ChevronLeft} to={editing ? '/assets/' + id : '/assets'}>Assets</Action>
    <Heading title={editing ? 'Edit asset' : 'Register an asset'} description="Record inventory, warranty information, and custody." />
    <Panel title="Asset information" className="form-panel">
      <State loading={employees.loading || existing.loading} error={employees.error || existing.error} retry={refresh}>
        <form className="form-grid" onSubmit={submit}>
          <Field label="Asset name"><input name="name" required maxLength={100} defaultValue={asset?.name} /></Field>
          <Field label="Asset type"><input name="asset_type" required maxLength={80} defaultValue={asset?.asset_type} placeholder="Laptop, monitor, printer…" /></Field>
          <Field label="Serial number"><input name="serial_number" required maxLength={100} defaultValue={asset?.serial_number} /></Field>
          <Field label="Manufacturer"><input name="manufacturer" required maxLength={100} defaultValue={asset?.manufacturer} /></Field>
          <Field label="Purchase date"><input type="date" name="purchase_date" defaultValue={asset?.purchase_date || ''} /></Field>
          <Field label="Warranty expiry"><input type="date" name="warranty_expiry" defaultValue={asset?.warranty_expiry || ''} /></Field>
          <Field label="Status"><Select name="status" options={assetStatuses} defaultValue={asset?.status || 'available'} /></Field>
          <Field label="Assigned employee" hint="Required when the status is Assigned."><Select name="employee_id" empty="Unassigned"
            options={(employees.data || []).filter((user) => user.role === 'employee' && (user.active || user.id === asset?.employee_id))}
            defaultValue={asset?.employee_id || ''} /></Field>
          <div className="form-actions wide"><FormError error={mutation.error} /><Action kind="secondary" to={editing ? '/assets/' + id : '/assets'}>Cancel</Action>
            <Save busy={mutation.busy}>{editing ? 'Save changes' : 'Register asset'}</Save></div>
        </form>
      </State>
    </Panel>
  </>
}

export function AssetDetail() {
  const { id } = useParams()
  const { user, revision, refresh } = useSession()
  const state = useData('/assets/' + id, revision)
  const directory = useData(user.role === 'admin' ? '/admin/users' : null, revision)
  const asset = state.data
  const name = (id) => id ? directory.data?.find((person) => person.id === id)?.name || 'Employee #' + id : 'Unassigned'
  return <>
    <Action kind="ghost" icon={ChevronLeft} to="/assets">Assets</Action>
    <State {...state} retry={refresh}>{asset && <>
      <Heading title={asset.name} description={asset.serial_number + ' · ' + asset.manufacturer}
        actions={user.role === 'admin' && <Action to={'/assets/' + id + '/edit'}>Edit asset</Action>} />
      <div className="detail-grid">
        <Panel title="Inventory details" action={<Badge value={asset.status} />}>
          <Details values={[[ 'Type', asset.asset_type], ['Manufacturer', asset.manufacturer], ['Serial number', asset.serial_number],
            ['Purchase date', asset.purchase_date], ['Warranty expiry', asset.warranty_expiry],
            ['Assigned to', user.role === 'admin' ? name(asset.employee_id) : user.name], ['Registered', dateTime(asset.created_at)]]} />
        </Panel>
        {user.role === 'admin' && <Panel title="Asset history">{asset.history.length ? <ul className="activity-list">{asset.history.map((entry) =>
          <li key={entry.id}><div><strong>{entry.summary}</strong>
            {entry.old_employee_id !== entry.new_employee_id && <p>{name(entry.old_employee_id)} to {name(entry.new_employee_id)}</p>}</div>
            <small>{dateTime(entry.created_at)}</small></li>)}</ul> : <Empty text="No asset history yet." />}</Panel>}
      </div>
    </>}</State>
  </>
}
