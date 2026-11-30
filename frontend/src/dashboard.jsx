import { Link } from 'react-router-dom'
import { Activity, Bell, CircleCheck, ClipboardList, Clock3, Headphones, Laptop, ListTodo, Plus, Ticket, Timer, TriangleAlert } from 'lucide-react'
import { dateTime, label, shortDate, useData } from './api'
import { Action, Badge, Empty, Heading, Panel, State, Table, useSession } from './ui'

const metricDetails = {
  total_tickets: ['Total tickets', Ticket, 'indigo', 'All recorded incidents'],
  open_tickets: ['Open tickets', ListTodo, 'amber', 'Incidents awaiting resolution'],
  resolved_tickets: ['Resolved tickets', CircleCheck, 'green', 'Resolved and closed incidents'],
  average_resolution_hours: ['Avg. resolution', Clock3, 'sky', 'Across resolved incidents', 'h'],
  sla_compliance: ['SLA compliance', Activity, 'green', 'Resolved within both targets', '%'],
  assigned_tickets: ['Assigned to me', Headphones, 'indigo', 'Active tickets in your queue'],
  in_progress: ['In progress', Timer, 'sky', 'Work currently underway'],
  overdue_tickets: ['Overdue tickets', TriangleAlert, 'rose', 'Active tickets past an SLA deadline'],
  my_open_tickets: ['My open tickets', Ticket, 'indigo', 'Incidents awaiting resolution'],
  my_resolved_tickets: ['My resolved tickets', CircleCheck, 'green', 'Resolved and closed incidents'],
  pending_requests: ['Pending requests', ClipboardList, 'amber', 'Requests awaiting completion'],
  assigned_assets: ['My assigned assets', Laptop, 'sky', 'Equipment currently assigned to you'],
}

export const ticketColumns = [
  ['Ticket', (row) => <Link className="record-link" to={'/tickets/' + row.id}><strong>{row.title}</strong><small>{row.number}</small></Link>],
  ['Status', (row) => <Badge value={row.status} />],
  ['Priority', (row) => <Badge value={row.priority} />],
  ['Assigned to', (row) => row.agent?.name || <span className="muted">Unassigned</span>],
  ['SLA', (row) => <Badge value={row.sla_status} />],
  ['Created', (row) => shortDate(row.created_at)],
]

function Metrics({ metrics }) {
  return <div className={'metric-grid metrics-' + Object.keys(metrics).length}>{Object.entries(metrics).map(([key, value]) => {
    const [title, Icon, color, description, unit = ''] = metricDetails[key]
    return <article className="metric panel" key={key}>
      <span className={'metric-icon ' + color}><Icon size={19} /></span>
      <p>{title}</p><strong>{value == null ? '—' : value}{value != null && unit && <span>{unit}</span>}</strong>
      <small>{description}</small>
    </article>
  })}</div>
}

const colors = ['#6551e8', '#9182ee', '#c0b7f7', '#e3dffa', '#b0c2de']

function StatusChart({ statuses }) {
  const rows = Object.entries(statuses)
  const total = rows.reduce((sum, [, amount]) => sum + amount, 0)
  let cursor = 0
  const segments = rows.map(([, amount], index) => {
    const from = cursor
    cursor += total ? amount / total * 100 : 0
    return colors[index] + ' ' + from + '% ' + cursor + '%'
  })
  const background = total ? 'conic-gradient(' + segments.join(',') + ')' : '#eaedf5'
  return <Panel title="Tickets by status" subtitle="Current distribution across the desk">
    <div className="status-chart">
      <div className="donut" style={{ background }} aria-hidden="true"><div><strong>{total}</strong><small>Total tickets</small></div></div>
      <ul>{rows.map(([name, amount], index) => <li key={name}><i style={{ background: colors[index] }} />
        <span>{label(name)}</span><strong>{amount}</strong></li>)}</ul>
    </div>
  </Panel>
}

function BarChart({ title, subtitle, items, priority = false }) {
  const rows = Object.entries(items)
  const max = Math.max(1, ...rows.map(([, amount]) => amount))
  return <Panel title={title} subtitle={subtitle}>
    {!rows.length ? <Empty /> : <ul className="bar-chart">{rows.map(([name, amount], index) =>
      <li key={name}><span>{priority ? label(name) : name.replace(/ \(#\d+\)$/, '')}</span><strong>{amount}</strong>
        <div className="bar-track" aria-hidden="true"><i style={{ width: amount / max * 100 + '%', background: colors[index % colors.length] }} /></div>
      </li>
    )}</ul>}
  </Panel>
}

export default function Dashboard({ report = false }) {
  const { user, revision, refresh } = useSession()
  const state = useData('/dashboard/' + user.role, revision)
  const data = state.data
  const admin = user.role === 'admin'
  const firstName = user.name.split(' ')[0]
  const subtitle = admin ? 'Monitor ticket activity, service levels, and team workload.'
    : user.role === 'agent' ? 'Review your queue and keep track of approaching deadlines.'
      : 'Track your support tickets, requests, and assigned equipment.'
  return <>
    <Heading title={report ? 'Reports & analytics' : 'Welcome back, ' + firstName} description={report ? 'Ticket distribution, resolution time, and service level performance.' : subtitle}
      actions={!report && <Action to="/tickets/new" icon={Plus}>New ticket</Action>} />
    <State {...state} retry={refresh}>{data && <>
      <Metrics metrics={data.metrics} />
      {admin && <div className="analytics-grid">
        <StatusChart statuses={data.statuses} />
        <BarChart title="Tickets by priority" subtitle="All incidents by urgency" items={data.priorities} priority />
        {report && <BarChart title="Agent workload" subtitle="Active assignments per support agent" items={data.workload} />}
      </div>}
      {report ? <Panel title="How service levels are measured">
        <p className="panel-copy">Compliance is the percentage of resolved incidents that met both response and resolution deadlines. All targets use calendar time.</p>
      </Panel> : <>
        <Panel title="Recent tickets" subtitle="Latest incidents you can access" action={<Action to="/tickets" kind="secondary">View tickets</Action>}>
          <Table rows={data.recent_tickets} columns={ticketColumns} empty="No tickets yet." />
        </Panel>
        {admin && <BarChart title="Agent workload" subtitle="Active assignments per support agent" items={data.workload} />}
        {!admin && <Panel title="Recent notifications" action={<Action to="/notifications" kind="secondary">View notifications</Action>}>
          {data.recent_notifications.length ? <ul className="activity-list">{data.recent_notifications.map((item) => <li key={item.id}>
            <span className="metric-icon indigo"><Bell size={17} /></span><div>
              {item.link ? <Link to={item.link}><strong>{item.title}</strong></Link> : <strong>{item.title}</strong>}
              <p>{item.message}</p></div><small>{dateTime(item.created_at)}</small></li>)}</ul> : <Empty text="You’re all caught up." />}
        </Panel>}
      </>}
    </>}</State>
  </>
}
