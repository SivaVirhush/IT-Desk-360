import { useContext, useState, createContext } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, ChevronDown, ChevronLeft, ChevronRight, CircleCheck, Inbox, LoaderCircle, Search, X } from 'lucide-react'
import { api, errorText, label } from './api'

export const Session = createContext(null)
export const useSession = () => useContext(Session)
export const Notice = createContext(null)

export function Action({ to, icon: Icon, children, kind = 'primary', className = '', ...props }) {
  const classes = 'button ' + kind + ' ' + className
  const content = <>{Icon && <Icon size={17} aria-hidden="true" />}{children}</>
  return to ? <Link to={to} className={classes} {...props}>{content}</Link>
    : <button className={classes} type="button" {...props}>{content}</button>
}

export function Heading({ title, description, actions }) {
  return <header className="page-heading"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{actions}</header>
}

export function Panel({ title, subtitle, action, children, className = '' }) {
  return <section className={'panel ' + className}>
    {title && <header className="panel-head"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</header>}
    {children}
  </section>
}

export function State({ loading, error, retry, children }) {
  if (loading) return <div className="panel loading" role="status"><span className="sr-only">Loading</span>
    <div /><div /><div /></div>
  if (error) return <div className="feedback error" role="alert"><AlertCircle size={19} /><span>{error}</span>
    {retry && <Action kind="secondary" onClick={retry}>Try again</Action>}</div>
  return children
}

export function Empty({ text = 'No results found.' }) {
  return <div className="empty"><Inbox size={24} /><p>{text}</p></div>
}

export function Badge({ value }) {
  return <span className={'badge badge-' + value}>{label(value)}</span>
}

export function Field({ label: name, children, wide, hint }) {
  return <label className={wide ? 'field wide' : 'field'}><span>{name}</span>{children}{hint && <small>{hint}</small>}</label>
}

export function Select({ options, empty, ...props }) {
  return <span className="select-wrap"><select {...props}>
    {empty !== undefined && <option value="">{empty}</option>}
    {options.map((option) => typeof option === 'object'
      ? <option key={option.id} value={option.id}>{option.name}</option>
      : <option key={option} value={option}>{label(option)}</option>)}
  </select><ChevronDown aria-hidden="true" size={15} /></span>
}

export function FilterSearch({ value, onChange, placeholder = 'Search records…' }) {
  return <label className="search-field"><Search size={17} aria-hidden="true" />
    <input aria-label={placeholder.replace('…', '')} value={value} maxLength={100} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
  </label>
}

export function Table({ columns, rows, empty }) {
  if (!rows.length) return <Empty text={empty} />
  return <div className="table-scroll"><table><thead><tr>
    {columns.map(([name]) => <th key={name} scope="col">{name}</th>)}
  </tr></thead><tbody>{rows.map((row) => <tr key={row.id}>
    {columns.map(([name, render]) => <td key={name}>{render(row)}</td>)}
  </tr>)}</tbody></table></div>
}

export function Pagination({ data, onChange }) {
  if (!data?.total) return null
  const start = (data.page - 1) * data.size + 1
  const pages = Math.ceil(data.total / data.size)
  return <div className="pagination"><span>{start}–{Math.min(data.page * data.size, data.total)} of {data.total}</span>
    <div><Action kind="secondary" icon={ChevronLeft} aria-label="Previous page" disabled={data.page <= 1} onClick={() => onChange(data.page - 1)} />
      <span>Page {data.page} of {pages}</span>
      <Action kind="secondary" icon={ChevronRight} aria-label="Next page" disabled={data.page >= pages} onClick={() => onChange(data.page + 1)} /></div>
  </div>
}

export function useMutation() {
  const { refresh } = useSession()
  const notice = useContext(Notice)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function run(method, url, data, message) {
    setBusy(true)
    setError('')
    try {
      const response = await api({ method, url, data })
      if (message) notice(message)
      refresh()
      return { ok: true, data: response.data }
    } catch (failure) {
      const message = errorText(failure)
      setError(message)
      return { ok: false, status: failure.response?.status }
    } finally {
      setBusy(false)
    }
  }
  return { run, busy, error, clear: () => setError('') }
}

export function FormError({ error }) {
  return error ? <div role="alert" className="feedback error"><AlertCircle size={17} />{error}</div> : null
}

export function Save({ busy, children = 'Save changes', kind = 'primary' }) {
  return <Action kind={kind} type="submit" icon={busy ? LoaderCircle : undefined} disabled={busy}>{busy ? 'Saving…' : children}</Action>
}

export function Toast({ text, close }) {
  return text ? <div className="toast" role="status"><CircleCheck size={19} />{text}
    <button type="button" aria-label="Dismiss message" onClick={close}><X size={17} /></button></div> : null
}

export function Details({ values }) {
  return <dl className="details">{values.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value ?? '—'}</dd></div>)}</dl>
}
