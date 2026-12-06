import { useEffect, useRef, useState } from 'react'
import { api, explain, json } from '../api/client'
import { useResource } from '../api/data'
import type { AgentRun } from '../api/useRun'
import type { AgentInput, ChatMemory, SessionHistory, SessionSummary } from '../types/api'
import { Inbox } from './Inbox'
import { AssistantMarkdown } from './AssistantMarkdown'
import { ChatAction } from './ChatAction'
import { RunDetails } from './RunDrawer'

function clock(value: number) {
  return String(Math.floor(value / 60)).padStart(2, '0') + ':' + String(value % 60).padStart(2, '0')
}
function MemoryCard({ item, changed }: { item: ChatMemory; changed: () => void }) {
  const [response, setResponse] = useState<ChatMemory>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const memory = response && response.id === item.id && item.status === 'pending' ? response : item
  async function decide(decision: 'remember' | 'ignore' | 'undo') {
    setBusy(true)
    setError('')
    try {
      const updated = await api<ChatMemory>('/chat/memories/' + item.id, json('PUT', { decision }))
      setResponse(updated)
      changed()
    } catch (e) {
      setError(explain(e))
      changed()
    } finally {
      setBusy(false)
    }
  }
  if (memory.status === 'undone' || memory.status === 'ignored')
    return (
      <small className="muted">
        {memory.status === 'undone' ? '已撤销' : '已忽略'} · {memory.title}
      </small>
    )
  return (
    <section className="memory-card" aria-label="偏好记忆卡">
      <small>{memory.status === 'pending' ? '要记住这件事吗？' : '已记住'}</small>
      <h3>{memory.title}</h3>
      {memory.kind === 'unavailable' && (
        <p>
          每{memory.weekdays.map((d) => '周' + '一二三四五六日'[d - 1]).join('、')} ·{' '}
          {clock(memory.start_minute!)}–{memory.end_minute! < memory.start_minute! ? '次日 ' : ''}
          {clock(memory.end_minute!)}
        </p>
      )}
      <p className="muted">「{memory.evidence}」</p>
      <div className="button-row">
        {memory.status === 'pending' ? (
          <>
            <button className="primary" disabled={busy} onClick={() => void decide('remember')}>
              记住
            </button>
            <button className="secondary" disabled={busy} onClick={() => void decide('ignore')}>
              忽略
            </button>
          </>
        ) : (
          <button className="text-btn" disabled={busy} onClick={() => void decide('undo')}>
            撤销记忆
          </button>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
    </section>
  )
}

const selectedKey = 'unilife.chat.session'
function lastSession() {
  try {
    return localStorage.getItem(selectedKey) || ''
  } catch {
    return ''
  }
}
export function ChatPanel({
  run,
  revision,
  refresh,
  view,
  week,
  editProfile,
}: {
  run: AgentRun
  revision: number
  refresh: () => void
  view: 'agenda' | 'assets' | 'simulation' | 'life' | 'campus' | 'settings'
  week?: string
  editProfile: () => void
}) {
  const [selected, setSelected] = useState(lastSession)
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  const [sessionsRev, setSessionsRev] = useState(0)
  const [newSession, setNewSession] = useState<SessionSummary>()
  const sessions = useResource<SessionSummary[]>('/chat/sessions', revision + sessionsRev)
  const stored = sessions.data ?? []
  const list =
    newSession && !stored.some((s) => s.id === newSession.id) ? [newSession, ...stored] : stored
  const active = run.busy && run.request?.session_id
  const id = active || (list.some((s) => s.id === selected) ? selected : list[0]?.id) || ''
  function choose(value: string) {
    setSelected(value)
    try {
      localStorage.setItem(selectedKey, value)
    } catch {
      /* Session is still available in SQLite. */
    }
  }
  async function create() {
    setCreating(true)
    try {
      const result = await api<SessionSummary>('/chat/sessions', { method: 'POST' })
      setNewSession(result)
      choose(result.id)
      setSessionsRev((n) => n + 1)
      return result.id
    } finally {
      setCreating(false)
    }
  }
  async function send(input: AgentInput) {
    if (run.busy) return false
    const session = id || (await create())
    choose(session)
    return run.start({ ...input, session_id: session, workspace_view: view, view_week: week })
  }
  return (
    <>
      <div className="session-bar">
        <label className="sr-only" htmlFor="chat-history">
          历史会话
        </label>
        <select
          id="chat-history"
          value={id}
          disabled={run.busy || creating || !list.length}
          onChange={(e) => choose(e.target.value)}
        >
          {!list.length && <option value="">新对话</option>}
          {list.map((s) => (
            <option key={s.id} value={s.id}>
              {s.title || '新对话'}
            </option>
          ))}
        </select>
        <button
          disabled={run.busy || creating}
          className="text-btn"
          onClick={() => {
            setError('')
            void create().catch((e) => setError(explain(e)))
          }}
        >
          新建会话
        </button>
      </div>
      {(sessions.error || error) && (
        <p role="alert">
          {sessions.error || error} <button onClick={() => setSessionsRev((n) => n + 1)}>重试</button>
        </p>
      )}
      {id ? (
        <Transcript
          key={'history:' + id}
          id={id}
          revision={revision + sessionsRev}
          run={run}
          refresh={refresh}
          editProfile={editProfile}
        />
      ) : (
        <p className="chat-empty">从这周的安排聊起，或告诉我一件你想记住的事。</p>
      )}
      {(!list.length || run.view.phase === 'error') && <ChatAction result={{ kind: 'local_control', control: 'model_settings', month: null }}
        refresh={refresh} profile={editProfile} revision={revision} />}
      <Inbox key={'compose:' + id} chat busy={run.busy || creating || !sessions.data} start={send} />
    </>
  )
}

function Transcript({
  id,
  revision,
  run,
  refresh,
  editProfile,
}: {
  id: string
  revision: number
  run: AgentRun
  refresh: () => void
  editProfile: () => void
}) {
  const history = useResource<SessionHistory>('/chat/sessions/' + id, revision)
  const turns = history.data?.turns ?? []
  const related = run.request?.session_id === id ? run.request : null
  const recorded = turns.find((t) => t.request_id === related?.request_id)
  const live = related && (run.busy || !recorded || recorded.status === 'running')
  const end = useRef<HTMLDivElement>(null)
  const follow = useRef(true)
  useEffect(() => {
    const el = end.current
    if (el && follow.current) el.scrollTop = el.scrollHeight
  }, [turns.length, run.view.text, run.view.approval, run.view.suggestions])
  const memories = history.data?.memories ?? []
  return (
    <div
      className="transcript"
      ref={end}
      aria-label="对话历史"
      onScroll={(e) => {
        const el = e.currentTarget
        follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 70
      }}
    >
      {history.error && (
        <p role="alert">
          {history.error} <button onClick={refresh}>重试</button>
        </p>
      )}
      {!turns.length && !live && history.data && <p className="chat-empty">这是新的一段对话。</p>}
      {turns
        .filter((t) => !live || t.request_id !== related?.request_id)
        .map((t) => (
          <article className="exchange" key={t.request_id}>
            <p className="utterance">{t.user_text}</p>
            {t.assistant_text && <AssistantMarkdown text={t.assistant_text} />}
            {t.status !== 'completed' && (
              <small className="muted">
                {
                  {
                    running: '处理中…',
                    cancelled: '操作已取消',
                    interrupted: '上次运行已中断',
                    error: '回复未完成',
                  }[t.status]
                }
              </small>
            )}
            {t.result && <ChatAction result={t.result} refresh={refresh} profile={editProfile} revision={revision} />}
            {memories
              .filter((m) => m.request_id === t.request_id)
              .map((m) => (
                <MemoryCard key={m.id} item={m} changed={refresh} />
              ))}
          </article>
        ))}
      {live && (
        <article className="exchange">
          <p className="utterance">{related.text}</p>
          <RunDetails run={run} showText={false} />
          {run.view.text && <AssistantMarkdown text={run.view.text} />}
          {run.view.result && <ChatAction result={run.view.result} refresh={refresh} profile={editProfile} revision={revision} />}
          {run.view.suggestions.map((m) => (
            <MemoryCard key={m.id} item={memories.find((x) => x.id === m.id) ?? m} changed={refresh} />
          ))}
        </article>
      )}
    </div>
  )
}
