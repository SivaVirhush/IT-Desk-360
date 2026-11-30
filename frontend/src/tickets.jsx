import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { ChevronLeft, Clock3, Filter, MessageSquare, Plus, RefreshCw, Shield, UserRound } from 'lucide-react'
import { dateTime, priorities, ticketStatuses, useData } from './api'
import { ticketColumns } from './dashboard'
import { Action, Badge, Details, Empty, Field, FilterSearch, FormError, Heading, Pagination, Panel, Save, Select, State, Table, useMutation, useSession } from './ui'

function useTicketFilters() {
  const [params, setParams] = useSearchParams()
  return [params, (key, value) => setParams((previous) => {
    const next = new URLSearchParams(previous)
    if (key !== 'page') next.delete('page')
    if (value) next.set(key, value)
    else next.delete(key)
    return next
  }, { replace: key === 'q' })]
}

export function Tickets() {
  const { user, revision, refresh } = useSession()
  const [params, setFilter] = useTicketFilters()
  const [advanced, setAdvanced] = useState(() => ['agent_id', 'start', 'end'].some((key) => params.has(key)))
  const categories = useData('/categories', revision)
  const directory = useData(user.role === 'admin' ? '/admin/users' : null, revision)
  const state = useData('/tickets?' + params, revision)
  const categoryOptions = categories.data || []
  const agentOptions = user.role === 'agent' ? [{ id: user.id, name: 'Assigned to me' }]
    : (directory.data || []).filter((record) => record.role === 'agent')
  const filter = (key) => ({ value: params.get(key) || '', onChange: (event) => setFilter(key, event.target.value) })
  return <>
    <Heading title="Tickets" description="Search incidents, track progress, and review service deadlines."
      actions={<Action to="/tickets/new" icon={Plus}>New ticket</Action>} />
    <Panel>
      <div className="filters">
        <FilterSearch value={params.get('q') || ''} onChange={(value) => setFilter('q', value)} placeholder="Search tickets…" />
        <Select aria-label="Status" empty="All statuses" options={ticketStatuses} {...filter('status')} />
        <Select aria-label="Priority" empty="All priorities" options={priorities} {...filter('priority')} />
        <Select aria-label="Category" empty="All categories" options={categoryOptions} {...filter('category_id')} />
        <Action kind="secondary" icon={Filter} aria-expanded={advanced} onClick={() => setAdvanced(!advanced)}>Filters</Action>
      </div>
      {advanced && <div className="filters advanced">
        {user.role !== 'employee' && <Field label="Assigned agent"><Select empty="Any agent" options={agentOptions} {...filter('agent_id')} /></Field>}
        <Field label="Created from"><input type="date" {...filter('start')} /></Field>
        <Field label="Created through"><input type="date" {...filter('end')} /></Field>
        {[...params.keys()].length > 0 && <Action kind="secondary" to="/tickets">Clear filters</Action>}
      </div>}
      <State {...state} retry={refresh}>{state.data && <>
        <Table rows={state.data.items} columns={ticketColumns} empty="No tickets match these filters." />
        <Pagination data={state.data} onChange={(page) => setFilter('page', page)} />
      </>}</State>
    </Panel>
  </>
}

export function NewTicket() {
  const { revision, refresh } = useSession()
  const categories = useData('/categories', revision)
  const assets = useData('/assets?status=assigned&size=100', revision)
  const navigate = useNavigate()
  const mutation = useMutation()
  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const result = await mutation.run('post', '/tickets', {
      title: form.get('title'), description: form.get('description'), category_id: Number(form.get('category')),
      priority: form.get('priority'), asset_id: Number(form.get('asset')) || null,
    }, 'Ticket created.')
    if (result.ok) navigate('/tickets/' + result.data.id)
  }
  return <>
    <Action to="/tickets" icon={ChevronLeft} kind="ghost">Tickets</Action>
    <Heading title="Report an incident" description="Tell the support team what happened and what is affected." />
    <Panel title="Incident details" className="form-panel">
      <State loading={categories.loading || assets.loading} error={categories.error || assets.error} retry={refresh}>
        {!categories.data?.length ? <Empty text="Ask an administrator to configure a ticket category before reporting an incident." /> :
          <form className="form-grid" onSubmit={submit}>
            <Field label="Title" wide><input name="title" required minLength={3} maxLength={160} placeholder="Example: Second display is not detected" /></Field>
            <Field label="Category"><Select name="category" empty="Select category" options={categories.data} required /></Field>
            <Field label="Priority"><Select name="priority" defaultValue="medium" options={priorities} /></Field>
            <Field label="Related asset" hint="Optional" wide><Select name="asset" empty="No asset linked" options={assets.data?.items || []} /></Field>
            <Field label="Description" wide hint="Include any error messages and steps you have already tried.">
              <textarea name="description" rows={6} maxLength={8000} required placeholder="Describe your issue…" />
            </Field>
            <div className="form-actions wide"><FormError error={mutation.error} /><Action kind="secondary" to="/tickets">Cancel</Action><Save busy={mutation.busy}>Create ticket</Save></div>
          </form>}
      </State>
    </Panel>
  </>
}

function TicketControls({ ticket }) {
  const { user, revision, refresh } = useSession()
  const [teamChoice, setTeamChoice] = useState(ticket.team?.id || '')
  const mutation = useMutation()
  const admin = user.role === 'admin'
  const owner = user.id === ticket.creator.id
  const assigned = ticket.agent?.id === user.id
  const staffEditor = admin || (user.role === 'agent' && assigned)
  const asEmployee = user.role === 'employee' && owner
  const active = !['closed', 'resolved'].includes(ticket.status)
  const teams = useData(admin ? '/admin/teams' : null, revision)
  const users = useData(admin ? '/admin/users' : null, revision)
  const agents = (teams.data || []).find((team) => team.id === Number(teamChoice))?.members.filter((member) =>
    users.data?.some((record) => record.id === member.id && record.active)) || []
  const canAccept = active && user.role === 'agent' && !ticket.agent && user.teams.some((team) => team.id === ticket.team?.id)
  const statusOptions = []
  if (staffEditor && ticket.status === 'assigned') statusOptions.push('in_progress')
  if (staffEditor && ticket.status === 'in_progress') statusOptions.push('resolved')
  if ((staffEditor || asEmployee) && ticket.status === 'resolved') statusOptions.push('closed', ticket.agent ? 'in_progress' : 'open')
  const canEdit = statusOptions.length > 0 || (staffEditor && active)
  const endpoint = '/tickets/' + ticket.id
  async function update(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const status = form.get('status') || undefined
    if (status === 'closed' && !window.confirm('Close this ticket? Closed tickets cannot be reopened.')) return
    await mutation.run('patch', endpoint, {
      version: ticket.version, status, priority: form.get('priority') || undefined,
    }, 'Ticket updated.')
  }
  async function assign(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    await mutation.run('post', endpoint + '/assign', {
      version: ticket.version, team_id: Number(form.get('team')), agent_id: Number(form.get('agent')) || null,
    }, 'Assignment saved.')
  }
  if (!(canEdit || canAccept || (admin && active))) return null
  return <Panel title="Ticket actions">
    <div className="stack panel-body">
      {canAccept && <Action icon={UserRound} disabled={mutation.busy} onClick={() => mutation.run('post', endpoint + '/assign', {
        version: ticket.version, team_id: ticket.team.id, agent_id: user.id,
      }, 'Ticket accepted.')}>Accept ticket</Action>}
      {canEdit && <form className="stack" onSubmit={update}>
        {!!statusOptions.length && <Field label="Change status"><Select name="status" empty="Keep current status" options={statusOptions} defaultValue="" /></Field>}
        {staffEditor && active && <Field label="Priority"><Select name="priority" defaultValue={ticket.priority} options={priorities} /></Field>}
        <Save busy={mutation.busy}>Update ticket</Save>
      </form>}
      {admin && active && <State loading={teams.loading || users.loading} error={teams.error || users.error} retry={refresh}>
        <form className="stack divided" onSubmit={assign}>
          <Field label="Support team"><Select required name="team" empty="Select team" options={teams.data || []}
            value={teamChoice} onChange={(e) => setTeamChoice(e.target.value)} /></Field>
          <Field label="Assigned agent"><Select key={teamChoice} name="agent" options={agents} empty="Unassigned"
            defaultValue={Number(teamChoice) === ticket.team?.id && agents.some((agent) => agent.id === ticket.agent?.id) ? ticket.agent.id : ''} /></Field>
          <Save busy={mutation.busy} kind="secondary">Save assignment</Save>
        </form>
      </State>}
      <FormError error={mutation.error} />
      {mutation.error && <Action kind="secondary" icon={RefreshCw} onClick={refresh}>Refresh ticket</Action>}
    </div>
  </Panel>
}

export function TicketDetail() {
  const { id } = useParams()
  const { user, revision, refresh } = useSession()
  const state = useData('/tickets/' + id, revision)
  const mutation = useMutation()
  const ticket = state.data
  const canAddNote = user.role === 'admin' || (user.role === 'agent' && (
    ticket?.agent?.id === user.id || user.teams.some((team) => team.id === ticket?.team?.id)
  ))
  async function comment(event) {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const result = await mutation.run('post', '/tickets/' + id + '/comments', {
      body: form.get('body'), internal: form.has('internal'),
    }, form.has('internal') ? 'Internal note added.' : 'Comment posted.')
    if (result.ok) formElement.reset()
  }
  const timeline = ticket ? [
    ...ticket.history.map((entry) => ({ ...entry, key: 'history-' + entry.id })),
    ...ticket.comments.map((entry) => ({ ...entry, key: 'comment-' + entry.id })),
  ].sort((a, b) => new Date(b.created_at) - new Date(a.created_at)) : []
  return <>
    <Action to="/tickets" icon={ChevronLeft} kind="ghost">Tickets</Action>
    <State {...state} retry={refresh}>{ticket && <>
      <Heading title={ticket.title} description={ticket.number + ' · Reported by ' + ticket.creator.name}
        actions={<div className="tag-row"><Badge value={ticket.status} /><Badge value={ticket.priority} /></div>} />
      <div className="detail-grid">
        <div className="stack">
          <Panel title="Description"><p className="panel-copy prose-text">{ticket.description}</p></Panel>
          <Panel title="Activity" subtitle="Comments and ticket changes">
            {timeline.length ? <ul className="activity-list">{timeline.map((entry) => <li key={entry.key}>
              <span className={'metric-icon ' + (entry.internal ? 'amber' : 'indigo')}>
                {entry.internal ? <Shield size={16} /> : entry.body ? <MessageSquare size={16} /> : <Clock3 size={16} />}</span>
              <div><strong>{(entry.author || entry.actor).name}</strong>{entry.internal && <> <Badge value="internal_note" /></>}
                <p className="prose-text">{entry.body || entry.summary}</p></div><small>{dateTime(entry.created_at)}</small>
            </li>)}</ul> : <Empty text="No activity yet." />}
            <form className="panel-body stack divided" onSubmit={comment}>
              <Field label="Add a comment"><textarea name="body" rows={3} maxLength={8000} required placeholder="Write an update…" /></Field>
              {canAddNote && <label className="checkbox"><input type="checkbox" name="internal" />Internal note visible to support staff</label>}
              <FormError error={mutation.error} /><div><Save busy={mutation.busy}>Post comment</Save></div>
            </form>
          </Panel>
        </div>
        <div className="stack">
          <Panel title="Ticket information"><Details values={[
            ['Category', ticket.category.name], ['Support team', ticket.team?.name], ['Assigned to', ticket.agent?.name],
            ['Created', dateTime(ticket.created_at)], ['Updated', dateTime(ticket.updated_at)],
            ['Related asset', ticket.asset_id && (user.role === 'admin' || user.id === ticket.creator.id)
              ? <Link to={'/assets/' + ticket.asset_id}>View equipment</Link> : null],
          ]} /></Panel>
          <Panel title="Service level" subtitle="Calendar time" action={<Badge value={ticket.sla_status} />}>
            <Details values={[[ 'Response due', dateTime(ticket.response_due_at)], ['Resolution due', dateTime(ticket.resolution_due_at)],
              ['First response', dateTime(ticket.responded_at)], ['Resolved', dateTime(ticket.resolved_at)]]} />
          </Panel>
          <TicketControls key={ticket.id + ':' + ticket.version} ticket={ticket} />
        </div>
      </div>
    </>}</State>
  </>
}
