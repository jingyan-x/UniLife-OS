import { useEffect, useRef, useState } from 'react'
import { api, ApiError, explain, json } from './client'
import { readStream } from './stream'
import type { AgentInput, AgentRequest, Approval, Outcome, RunEvent, ChatMemory } from '../types/api'

interface Trace {
  id: string
  tool: string
  summary?: string
  ok?: boolean
}
interface RunView {
  phase: 'idle' | 'running' | 'reconnecting' | 'disconnected' | 'completed' | 'cancelled' | 'error'
  steps: string[]
  calls: Trace[]
  approval?: Approval
  text: string
  message?: string
  result?: Outcome | null
  suggestions: ChatMemory[]
}
const empty: RunView = { phase: 'idle', steps: [], calls: [], text: '', suggestions: [] }
const key = 'unilife.pending-run.v1'
function restored(): AgentRequest | null {
  try {
    return JSON.parse(sessionStorage.getItem(key) ?? 'null')
  } catch {
    return null
  }
}
function persist(request: AgentRequest | null) {
  try {
    if (request) sessionStorage.setItem(key, JSON.stringify(request))
    else sessionStorage.removeItem(key)
  } catch {
    /* An active tab can still receive events when browser storage is disabled. */
  }
}
function apply(state: RunView, event: RunEvent): RunView {
  switch (event.type) {
    case 'memory_suggestion':
      return { ...state, suggestions: [...state.suggestions, event.payload.memory] }
    case 'plan':
      return { ...state, steps: event.payload.steps }
    case 'tool_start':
      return {
        ...state,
        calls: [...state.calls, { id: event.payload.call_id, tool: event.payload.tool }],
      }
    case 'tool_result':
      return {
        ...state,
        calls: state.calls.map((c) =>
          c.id === event.payload.call_id
            ? { ...c, ok: event.payload.ok, summary: event.payload.summary }
            : c,
        ),
      }
    case 'hitl_required':
      return { ...state, approval: event.payload }
    case 'token':
      return { ...state, text: state.text + event.payload.text }
    case 'done':
      return {
        ...state,
        phase: event.payload.status,
        result: event.payload.result,
        approval: undefined,
        message: undefined,
      }
    case 'error':
      return { ...state, phase: 'error', approval: undefined, message: event.payload.message }
  }
}
export function useRun(onEvent: (event: RunEvent, request: AgentRequest) => void) {
  const [request, setRequest] = useState<AgentRequest | null>(restored)
  const [view, setView] = useState<RunView>(empty)
  const [attempt, setAttempt] = useState(0)
  const [deciding, setDeciding] = useState(false)
  const cursor = useRef(0)
  const active = useRef(Boolean(request))
  const callback = useRef(onEvent)
  callback.current = onEvent

  useEffect(() => {
    if (!request || !active.current) return
    const controller = new AbortController()
    let timer: number | undefined
    async function connect(retries: number) {
      setView((s) => ({ ...s, phase: retries ? 'reconnecting' : 'running', message: undefined }))
      try {
        await readStream(request!, cursor.current, controller.signal, (id, event) => {
          if (controller.signal.aborted) return
          cursor.current = id
          if (event.type === 'done' || event.type === 'error') {
            persist(null)
            active.current = false
          }
          setView((s) => apply({ ...s, phase: 'running' }, event))
          callback.current(event, request!)
        })
      } catch (e) {
        if (controller.signal.aborted) return
        if (e instanceof ApiError && e.status < 500) {
          active.current = false
          persist(null)
          setView((s) => ({ ...s, phase: 'error', approval: undefined, message: explain(e) }))
        } else if (retries < 3) {
          setView((s) => ({ ...s, phase: 'reconnecting' }))
          timer = window.setTimeout(() => void connect(retries + 1), 500 * 2 ** retries)
        } else
          setView((s) => ({
            ...s,
            phase: 'disconnected',
            message: '执行流暂时断开，可以从上次进度重连。',
          }))
      }
    }
    void connect(0)
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [request, attempt])

  function start(input: AgentInput) {
    if (active.current) return false
    const next = { ...input, request_id: crypto.randomUUID() }
    active.current = true
    cursor.current = 0
    persist(next)
    setView({ ...empty, phase: 'running' })
    setRequest(next)
    return true
  }
  async function decide(decision: 'confirm' | 'cancel') {
    const card = view.approval
    if (!card || deciding) return
    setDeciding(true)
    try {
      await api(
        '/agent/confirm/' + card.task_id,
        json('POST', { run_id: card.run_id, revision: card.revision, decision }),
      )
      setView((s) =>
        s.approval?.task_id === card.task_id ? { ...s, approval: undefined, message: undefined } : s,
      )
    } catch (e) {
      setView((s) => (s.approval?.task_id === card.task_id ? { ...s, message: explain(e) } : s))
    } finally {
      setDeciding(false)
    }
  }
  return {
    request,
    view,
    busy: active.current,
    start,
    decide,
    deciding,
    reconnect: () => setAttempt((n) => n + 1),
  }
}
export type AgentRun = ReturnType<typeof useRun>
