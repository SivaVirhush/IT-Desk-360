import { useState } from 'react'
import { NavLink, useParams, useSearchParams } from 'react-router-dom'
import { Pencil, Plus } from 'lucide-react'
import { dateTime, label, priorities, roles, useData } from './api'
import { Action, Badge, Field, FormError, Heading, Pagination, Panel, Save, Select, State, Table, useMutation, useSession } from './ui'

const sections = [
  ['users', 'Users'], ['teams', 'Support teams'], ['categories', 'Ticket categories'],
  ['policies', 'SLA policies'], ['audit', 'Audit log'], ['delivery', 'Email delivery'],
]
const editable = {
  users: { singular: 'user', endpoint: '/admin/users' },
  teams: { singular: 'team', endpoint: '/admin/teams' },
  categories: { singular: 'category', endpoint: '/admin/categories' },
  policies: { singular: 'policy', endpoint: '/admin/policies' },
}
const roleOptions = Object.entries(roles).map(([id, name]) => ({ id, name }))
const commonDate = ['Date', (row) => dateTime(row.created_at)]
const columns = {
  users: [['Name', (row) => <><strong>{row.name}</strong><small className="row-meta">{row.email}</small></>],
    ['Role', (row) => roles[row.role]], ['Department', (row) => row.department || '—'],
    ['Account', (row) => <Badge value={row.active ? 'active' : 'inactive'} />]],
  teams: [['Team', (row) => <strong>{row.name}</strong>], ['Description', (row) => row.description || '—'],
    ['Members', (row) => row.members.map((person) => person.name).join(', ') || '—']],
  categories: [['Category', (row) => <strong>{row.name}</strong>]],
  policies: [['Priority', (row) => <Badge value={row.priority} />], ['Response', (row) => row.response_minutes + ' min'],
    ['Resolution', (row) => row.resolution_minutes + ' min']],
  audit: [['Action', (row) => label(row.action)], ['Actor', (row) => row.actor.name],
    ['Record', (row) => label(row.entity) + ' #' + row.entity_id], ['Summary', (row) => row.summary], commonDate],
  delivery: [['Notification', (row) => <strong>{row.title}</strong>], ['Recipient', (row) => row.user.name],
    ['Delivery', (row) => <Badge value={row.delivery_status} />], ['Attempts', (row) => row.delivery_attempts],
    ['Last attempt', (row) => dateTime(row.last_attempt_at)], ['Error', (row) => row.delivery_error || '—']],
}

function AdminForm({ section, record, done, boards, users, retry }) {
  const mutation = useMutation()
  const { endpoint, singular } = editable[section]
  const creating = !record?.id
  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const data = Object.fromEntries(form)
    let path = endpoint
    let method = creating ? 'post' : 'put'
    if (section === 'users') {
      data.active = form.has('active')
      data.password ||= null
      if (record?.active && !data.active && !window.confirm('Deactivate this user? They will lose access until reactivated.')) return
    }
    if (section === 'teams') {
      data.member_ids = form.getAll('member_ids').map(Number)
    }
    if (section === 'categories') {
      data.team_id = Number(data.team_id) || null
    }
    if (section === 'policies') {
      method = 'put'
      path += '/' + data.priority
      delete data.priority
      data.response_minutes = Number(data.response_minutes)
      data.resolution_minutes = Number(data.resolution_minutes)
    } else if (!creating) {
      path += '/' + record.id
    }
    const result = await mutation.run(method, path, data, label(singular) + ' saved.')
    if (result.ok) done()
  }
  return <Panel title={(creating ? 'New ' : 'Edit ') + singular}>
    <State loading={(section === 'teams' && users.loading) || (section === 'categories' && boards.loading)}
      error={(section === 'teams' && users.error) || (section === 'categories' && boards.error)} retry={retry}>
      <form className="form-grid" onSubmit={submit}>
        {section !== 'policies' && <Field label="Name"><input required name="name" maxLength={100} defaultValue={record?.name} /></Field>}
        {section === 'users' && <>
          <Field label="Email"><input required type="email" name="email" maxLength={254} defaultValue={record?.email} /></Field>
          <Field label="Role"><Select options={roleOptions} name="role" defaultValue={record?.role || 'employee'} /></Field>
          <Field label="Department"><input name="department" maxLength={100} defaultValue={record?.department} /></Field>
          <Field label={creating ? 'Password' : 'New password'} hint={creating ? 'Use at least 10 characters.' : 'Leave blank to keep the existing password.'}>
            <input type="password" name="password" required={creating} minLength={10} maxLength={128} autoComplete="new-password" /></Field>
          <label className="checkbox"><input type="checkbox" name="active" defaultChecked={record?.active ?? true} />Active account</label>
        </>}
        {section === 'teams' && <>
          <Field label="Description"><input name="description" maxLength={300} defaultValue={record?.description} /></Field>
          <fieldset className="wide members"><legend>Support agents</legend>
            {(users.data || []).filter((person) => person.role === 'agent' && person.active).map((person) =>
              <label className="checkbox" key={person.id}><input type="checkbox" name="member_ids" value={person.id}
                defaultChecked={record?.members.some((member) => member.id === person.id)} />{person.name}</label>)}
          </fieldset>
        </>}
        {section === 'categories' && <Field label="Default support team"><Select name="team_id" empty="No default team"
          options={boards.data || []} defaultValue={record?.team_id || ''} /></Field>}
        {section === 'policies' && <>
          <Field label="Priority">{record?.id ? <><input type="hidden" name="priority" value={record.priority} /><Badge value={record.priority} /></>
            : <Select name="priority" options={priorities} />}</Field>
          <Field label="Response target (minutes)"><input type="number" name="response_minutes" required min={1} max={525600}
            defaultValue={record?.response_minutes} /></Field>
          <Field label="Resolution target (minutes)"><input type="number" name="resolution_minutes" required min={1} max={525600}
            defaultValue={record?.resolution_minutes} /></Field>
        </>}
        <div className="form-actions wide"><FormError error={mutation.error} /><Action kind="secondary" onClick={done}>Cancel</Action><Save busy={mutation.busy} /></div>
      </form>
    </State>
  </Panel>
}

function AdminSection({ section }) {
  const { revision, refresh } = useSession()
  const [params, setParams] = useSearchParams()
  const [edit, setEdit] = useState(null)
  const config = editable[section]
  const endpoint = section === 'categories' ? '/categories' : '/admin/' + section
  const state = useData(endpoint + (config ? '' : '?page=' + (params.get('page') || '1')), revision)
  const boards = useData(section === 'categories' ? '/admin/teams' : null, revision)
  const users = useData(section === 'teams' && edit ? '/admin/users' : null, revision)
  const tableColumns = [...columns[section]]
  if (section === 'categories') tableColumns.push(['Default support team', (row) => boards.data?.find((team) => team.id === row.team_id)?.name || '—'])
  if (config) tableColumns.push(['Actions', (row) => <Action icon={Pencil} kind="ghost" onClick={() => setEdit(row)}>Edit</Action>])
  return <>
    {edit && <AdminForm key={edit.id || 'new'} section={section} record={edit} done={() => setEdit(null)} boards={boards} users={users} retry={refresh} />}
    <Panel title={sections.find(([key]) => key === section)[1]}
      subtitle={section === 'policies' ? 'Calendar minutes. Changes apply to new tickets and priority changes.' : undefined}
      action={config && section !== 'policies' && <Action icon={Plus} onClick={() => setEdit({})}>New {config.singular}</Action>}>
      <State loading={state.loading || boards.loading} error={state.error || boards.error} retry={refresh}>{state.data && <>
        <Table columns={tableColumns} rows={config ? state.data : state.data.items} />
        {!config && <Pagination data={state.data} onChange={(page) => setParams({ page })} />}
      </>}</State>
    </Panel>
  </>
}

export default function Administration() {
  const { section = 'users' } = useParams()
  return <>
    <Heading title="Administration" description="Manage the workspace, support routing, and service policies." />
    <nav className="tabs" aria-label="Administration sections">{sections.map(([key, title]) =>
      <NavLink key={key} to={'/admin/' + key}>{title}</NavLink>)}</nav>
    {columns[section] ? <AdminSection key={section} section={section} /> : <Panel title="Section not found"><p className="panel-copy">Choose a section above.</p></Panel>}
  </>
}
