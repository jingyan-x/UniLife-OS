import { useEffect, useState } from 'react'
import companion from '../../../static/campus-companion.webp'
import { api, ApiError, explain } from '../api/client'
import { useRun } from '../api/useRun'
import { Inbox } from '../components/Inbox'
import { ProfileDialog } from '../components/ProfileDialog'
import { RunDrawer } from '../components/RunDrawer'
import { ChatPanel } from '../components/ChatPanel'
import { ServiceStatus } from '../components/ServiceStatus'
import type { Outcome, Profile } from '../types/api'
import { Agenda } from './Agenda'
import { Assets } from './Assets'
import { Simulation } from './Simulation'
import { Life } from './Life'
import { CampusTools } from './CampusTools'
import { ModelSettings } from './ModelSettings'

const views = {
  agenda: '情报与日程',
  life: '生活记录',
  campus: '校园工具',
  assets: '数字资产',
  simulation: '负载推演',
  settings: '模型设置',
}
type View = keyof typeof views
export function Workspace() {
  const [view, setView] = useState<View>('agenda')
  const [visited, setVisited] = useState<View[]>(['agenda'])
  function select(next: View) {
    setView(next)
    setVisited((current) => (current.includes(next) ? current : [...current, next]))
  }
  const [revision, setRevision] = useState(0)
  const [profileAttempt, setProfileAttempt] = useState(0)
  const [profile, setProfile] = useState<Profile | null>()
  const [profileError, setProfileError] = useState('')
  const [editing, setEditing] = useState(false)
  const [drawer, setDrawer] = useState(false)
  const [collapsed, setCollapsed] = useState(false)
  const [mode, setMode] = useState<'chat' | 'trace'>('chat')
  const [agendaWeek, setAgendaWeek] = useState<string>()
  const [simulationWeek, setSimulationWeek] = useState<string>()
  function openPane(next: 'chat' | 'trace') {
    setMode(next)
    setCollapsed(false)
    setDrawer(true)
  }
  const [forms, setForms] = useState<Outcome | null>()
  const [simulation, setSimulation] = useState<Extract<Outcome, { kind: 'simulation' }>>()
  function refresh() {
    setRevision((n) => n + 1)
    setSimulation(undefined)
  }
  useEffect(() => {
    const c = new AbortController()
    setProfileError('')
    api<Profile>('/profile', { signal: c.signal })
      .then((p) => {
        if (!c.signal.aborted) setProfile(p)
      })
      .catch((e) => {
        if (!c.signal.aborted) {
          if (e instanceof ApiError && e.status === 404) setProfile(null)
          else setProfileError(explain(e))
        }
      })
    return () => c.abort()
  }, [profileAttempt])
  const run = useRun((event, request) => {
    if (event.type === 'plan') {
      setMode(request.session_id ? 'chat' : 'trace')
      setCollapsed(false)
    } else if (event.type === 'tool_start') {
      const tool = event.payload.tool
      if (['notice', 'schedule', 'reschedule_overdue_tasks', 'query_schedule', 'assess_course_load', 'revise_course_loads', 'save_fixed_period'].includes(tool))
        select('agenda')
      else if (tool === 'form' || tool === 'asset' || tool === 'query_assets') {
        select('assets')
        setForms(null)
      } else if (tool === 'simulate') select('simulation')
      else if (tool === 'record_life' || tool === 'query_life') select('life')
    } else if (event.type === 'hitl_required') openPane(request.session_id ? 'chat' : 'trace')
    else if (
      event.type === 'tool_result' &&
      request.session_id &&
      event.payload.ok &&
      ['asset', 'notice', 'schedule', 'reschedule_overdue_tasks', 'record_life', 'assess_course_load',
        'revise_course_loads', 'import_ledger', 'save_fixed_period', 'recheck_notice', 'update_profile', 'update_memory'].includes(
        event.payload.tool || '',
      )
    ) {
      if (event.payload.tool === 'update_profile') setProfileAttempt(n => n + 1)
      refresh()
    }
    else if (
      request.session_id &&
      (event.type === 'error' || (event.type === 'done' && event.payload.status === 'cancelled'))
    )
      setRevision((n) => n + 1)
    else if (event.type === 'done' && event.payload.status === 'completed') {
      const result = event.payload.result
      refresh()
      for (const item of result?.kind === 'actions' ? result.items : (result ? [result] : [])) {
        if (item.kind === 'simulation') setSimulation(item)
        if (item.kind === 'export' || item.kind === 'missing') setForms(item)
      }
    }
  })
  useEffect(() => {
    if (run.view.phase === 'error' || run.view.phase === 'disconnected')
      openPane(run.request?.session_id ? 'chat' : 'trace')
  }, [run.view.phase, run.request?.session_id])
  const today = new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: 'long',
    day: 'numeric',
    weekday: 'long',
  }).format(new Date())
  const retry = () => {
    setProfileAttempt((n) => n + 1)
    refresh()
  }
  return (
    <div className="workspace">
      <header className="mast">
        <div className="brand">
          <span className="unilife-ring" aria-hidden="true" />
          UniLife OS
        </div>
        <div className="mast-actions">
          <ServiceStatus onRetry={retry} />
          <button className="secondary" onClick={() => openPane('chat')}>
            打开对话
          </button>
          <button
            className="profile-btn"
            disabled={profile === undefined || run.busy}
            onClick={() => setEditing(true)}
          >
            个人资料
          </button>
        </div>
      </header>
      <main>
        <div className="hero">
          <div className="hero-title">
            <p>{today}</p>
            <h1>校园工作台</h1>
          </div>
          <div className="hero-art" aria-hidden="true">
            <span className="orbit" />
            <span className="unilife-ring" />
            <img src={companion} alt="" />
          </div>
        </div>
        <div className={'workarea' + (collapsed ? ' pane-collapsed' : '')}>
          <section className="views" aria-label="工作视图">
            <Inbox busy={run.busy} start={run.start} />
            {profile === null && (
              <div className="setup">
                <span>先补上学院、年级和精力预算，让通知和日程适合你。</span>
                <button className="text-btn" disabled={run.busy} onClick={() => setEditing(true)}>
                  填写个人资料
                </button>
              </div>
            )}
            {profileError && (
              <p role="alert">
                {profileError} <button onClick={retry}>重新加载资料</button>
              </p>
            )}
            <nav className="view-nav" aria-label="工作视图切换">
              {(Object.keys(views) as View[]).map((v) => (
                <button key={v} onClick={() => select(v)} aria-current={view === v ? 'page' : undefined}>
                  {views[v]}
                </button>
              ))}
            </nav>
            {visited.includes('life') && (
              <div hidden={view !== 'life'}>
                <Life revision={revision} refresh={refresh} />
              </div>
            )}
            {visited.includes('campus') && (
              <div hidden={view !== 'campus'}>
                <CampusTools refresh={refresh} start={run.start} />
              </div>
            )}
            {view === 'settings' && <ModelSettings />}
            <div hidden={view !== 'agenda'}>
              <Agenda
                onWeek={setAgendaWeek}
                revision={revision}
                refresh={refresh}
                run={run}
                openTrace={() => openPane('trace')}
              />
            </div>
            {visited.includes('assets') && (
              <div hidden={view !== 'assets'}>
                <Assets revision={revision} result={forms} refresh={refresh} />
              </div>
            )}
            {visited.includes('simulation') && (
              <div hidden={view !== 'simulation'}>
                <Simulation
                  onWeek={setSimulationWeek}
                  key={simulation ? JSON.stringify(simulation.request) : 'draft'}
                  result={simulation}
                  revision={revision}
                  hasProfile={!!profile}
                  busy={run.busy}
                  advise={(scenario) => run.start({ simulation: scenario })}
                />
              </div>
            )}
          </section>
          <button className="mobile-trigger" onClick={() => openPane('trace')}>
            执行记录{run.view.approval && ' · 待审批'}
          </button>
          <RunDrawer
            run={run}
            open={drawer}
            collapsed={collapsed}
            mode={mode}
            select={setMode}
            close={() => {
              setDrawer(false)
              setCollapsed(true)
            }}
          >
            <ChatPanel
              run={run}
              view={view}
              editProfile={() => setEditing(true)}
              week={view === 'agenda' ? agendaWeek : view === 'simulation' ? simulationWeek : undefined}
              revision={revision}
              refresh={refresh}
            />
          </RunDrawer>
        </div>
      </main>
      {editing && (
        <ProfileDialog
          profile={profile ?? null}
          close={() => setEditing(false)}
          saved={(p) => {
            setProfile(p)
            setEditing(false)
            refresh()
          }}
        />
      )}
    </div>
  )
}
