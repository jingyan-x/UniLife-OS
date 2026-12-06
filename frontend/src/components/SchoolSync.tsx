import { useEffect, useRef, useState } from 'react'
import { API_ORIGIN, api, explain, json } from '../api/client'

interface Term {
  start: string
  weeks: number
  periods: Record<string, string>
}
interface Job {
  id: string
  state: 'waiting' | 'reading' | 'needs_times' | 'review' | 'done' | 'cancelled' | 'failed'
  term: Term
  missing: number[]
  error: string | null
  changes: {
    revision: number
    added: number
    updated: number
    removed: number
    total: number
    removed_examples: string[]
  } | null
}
interface State {
  job: Job | null
  last_term: Term | null
}
const path = '/schools/suat/timetable'
const blank: Term = { start: '', weeks: 20, periods: {} }
const pending = (job?: Job | null) =>
  job && ['waiting', 'reading', 'needs_times', 'review'].includes(job.state)

export function SchoolSync({ busy, onSaved }: { busy: boolean; onSaved: (term: Term) => void }) {
  const [state, setState] = useState<State>()
  const [attempt, setAttempt] = useState(0)
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const [edit, setEdit] = useState(false)
  const watch = useRef<string>()
  const onDone = useRef(onSaved)
  onDone.current = onSaved
  const job = state?.job
  const waiting = job?.state === 'waiting' || job?.state === 'reading'
  useEffect(() => {
    let timer: number
    const abort = new AbortController()
    async function poll() {
      try {
        const snapshot = await api<State>(path, { signal: abort.signal })
        if (abort.signal.aborted) return
        setState(snapshot)
        setError('')
        if (pending(snapshot.job)) watch.current = snapshot.job!.id
        if (snapshot.job?.state === 'done' && watch.current === snapshot.job.id) {
          watch.current = undefined
          onDone.current(snapshot.job.term)
        }
        if (snapshot.job?.state === 'waiting' || snapshot.job?.state === 'reading')
          timer = window.setTimeout(poll, 600)
      } catch (e) {
        if (!abort.signal.aborted) setError(explain(e))
      }
    }
    void poll()
    return () => {
      abort.abort()
      clearTimeout(timer)
    }
  }, [attempt])
  async function action(suffix: string, term?: Term) {
    if (sending) return
    setSending(true)
    setError('')
    try {
      const result = await api<Job>(path + suffix, term ? json('POST', term) : { method: 'POST' })
      watch.current = result.id
      setState((s) => ({ last_term: s?.last_term ?? null, job: result }))
      setEdit(false)
      setAttempt((n) => n + 1)
    } catch (e) {
      setError(explain(e))
    } finally {
      setSending(false)
    }
  }
  return (
    <section className="school-sync" aria-label="深圳理工课表同步">
      <div className="school-actions">
        <button
          className="secondary"
          disabled={busy || sending || !!pending(job) || !state}
          onClick={() => {
            if (state?.last_term) void action('', state.last_term)
            else setEdit(true)
          }}
        >
          同步深理工教务
        </button>
        {state?.last_term && !pending(job) && (
          <button className="text-btn" disabled={busy || sending} onClick={() => setEdit(true)}>
            学期设置
          </button>
        )}
        <a href={API_ORIGIN + '/api/schools/suat/extension.zip'}>下载浏览器扩展</a>
      </div>
      {edit && (
        <TermSettings
          term={state?.last_term ?? blank}
          close={() => setEdit(false)}
          start={(term) => void action('', term)}
          sending={sending}
          error={error}
        />
      )}
      {waiting && (
        <p aria-live="polite">
          {job.state === 'waiting' ? '正在连接默认浏览器中的扩展。' : '浏览器已连接。'}
          请在学校页面选好本学期的完整个人课表，点击「同步到 UniLife」。
        </p>
      )}
      {job?.state === 'needs_times' && (
        <PeriodSettings
          key={job.id}
          job={job}
          sending={sending}
          submit={(term) => void action('/' + job.id + '/times', term)}
        />
      )}
      {job?.state === 'review' && job.changes && (
        <div className="school-review">
          <h3>核对学期变更</h3>
          {job.error && <p role="alert">{job.error}</p>}
          <p>
            与上次相比，新增 {job.changes.added}、修改 {job.changes.updated}、移除 {job.changes.removed}{' '}
            个时段。{job.changes.removed > 0 && '将移除的时段包括'}
          </p>
          <ul>
            {job.changes.removed_examples.map((x, i) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
          <p>如果刚才选的是周视图或筛选结果，请取消并同步完整学期。</p>
          <button
            className="primary"
            disabled={sending || busy}
            onClick={() => void action('/' + job.id + '/confirm?revision=' + job.changes!.revision)}
          >
            确认更新此学期
          </button>
        </div>
      )}
      {pending(job) && job && (
        <button
          className="text-btn"
          disabled={sending}
          onClick={() => void action('/' + job.id + '/cancel')}
        >
          取消同步
        </button>
      )}
      {job?.state === 'failed' && <p role="alert">{job.error}</p>}
      {job?.state === 'done' && job.changes && (
        <p className="muted" aria-live="polite">
          同步完成 · 学期始于 {job.term.start} · 共 {job.changes.total} 个时段，新增 {job.changes.added}
          、修改 {job.changes.updated}、移除 {job.changes.removed}。
        </p>
      )}
      {job?.state === 'cancelled' && <p className="muted">已取消本次同步。</p>}
      {error && !edit && (
        <p role="alert">
          {error} <button onClick={() => setAttempt((n) => n + 1)}>重新读取状态</button>
        </p>
      )}
    </section>
  )
}

function TermSettings({
  term,
  close,
  start,
  sending,
  error,
}: {
  term: Term
  close: () => void
  start: (t: Term) => void
  sending: boolean
  error: string
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const [first, setFirst] = useState(term.start)
  const [weeks, setWeeks] = useState(String(term.weeks))
  const [keep, setKeep] = useState(true)
  const [invalid, setInvalid] = useState('')
  useEffect(() => {
    ref.current?.showModal()
  }, [])
  return (
    <dialog ref={ref} aria-label="深理工学期设置" onCancel={close}>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (new Date(first + 'T12:00:00Z').getUTCDay() !== 1) {
            setInvalid('请选择教学第一周的周一。')
            return
          }
          start({ start: first, weeks: Number(weeks), periods: keep ? term.periods : {} })
        }}
      >
        <div className="section-heading">
          <h2>同步深理工课表</h2>
          <button type="button" aria-label="关闭学期设置" onClick={close}>
            ×
          </button>
        </div>
        <p className="muted">
          首次使用请解压浏览器扩展，在默认 Edge 或 Chrome 的扩展管理页加载该文件夹。登录在学校页面完成。
        </p>
        <div className="fields">
          <label>
            教学第一周的周一
            <input required type="date" value={first} onChange={(e) => setFirst(e.target.value)} />
          </label>
          <label>
            学期周数
            <input
              required
              type="number"
              min="1"
              max="53"
              value={weeks}
              onChange={(e) => setWeeks(e.target.value)}
            />
          </label>
        </div>
        <p className="muted">没有标注周次的课程按所选学期每周重复。请在教务页面选择同一学期。</p>
        {Object.keys(term.periods).length > 0 && (
          <label>
            <input type="checkbox" checked={keep} onChange={(e) => setKeep(e.target.checked)} />{' '}
            沿用上次确认的节次时钟
          </label>
        )}
        {(invalid || error) && <p role="alert">{invalid || error}</p>}
        <button className="primary" disabled={sending}>
          打开默认浏览器同步
        </button>
      </form>
    </dialog>
  )
}

function PeriodSettings({
  job,
  sending,
  submit,
}: {
  job: Job
  sending: boolean
  submit: (term: Term) => void
}) {
  return (
    <form
      className="school-review"
      onSubmit={(e) => {
        e.preventDefault()
        const fields = new FormData(e.currentTarget)
        const periods = { ...job.term.periods }
        for (const p of job.missing) periods[p] = fields.get('a' + p) + '-' + fields.get('z' + p)
        submit({ ...job.term, periods })
      }}
    >
      <h3>补全节次时间</h3>
      <p>教务只给出了节号。请按本学期作息表填写，保存后继续使用这次已读取的课表。</p>
      {job.missing.map((p) => (
        <div className="period-row" key={p}>
          <b>第 {p} 节</b>
          <input type="time" required name={'a' + p} aria-label={'第' + p + '节开始'} /> 至
          <input type="time" required name={'z' + p} aria-label={'第' + p + '节结束'} />
        </div>
      ))}
      <button className="secondary" disabled={sending}>
        应用节次时间
      </button>
    </form>
  )
}
