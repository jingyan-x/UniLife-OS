import { useEffect, useRef, useState } from 'react'
import { API_ORIGIN } from '../api/client'
import { AssistantMarkdown } from './AssistantMarkdown'
import { campusTime } from '../api/data'
import type { AgentRun } from '../api/useRun'
import type { Outcome } from '../types/api'

const tools: Record<string, string> = {
  record_life:'保存生活记录',query_life:'查询生活记录',
  estimate_fitness:'计算成人训练参考',check_arrival:'核算校园赶路时间',prepare_invitation:'准备小组邀约',
  route: '识别请求',
  notice: '核对通知与前置要求',
  schedule: '安排任务',
  reschedule_overdue_tasks: '重排逾期任务',
  asset: '提取资产字段',
  form: '填表与材料检查',
  simulate: '计算负载变化',
  query_schedule: '查询日程与冲突',
  assess_course_load: '评估课程认知负荷',
  revise_course_loads: '更正课程负荷', update_profile: '更新个人资料', save_fixed_period: '保存手工课表',
  open_local_control: '准备本机操作卡', import_ledger: '导入账本', cash_plan: '试算现金安排',
  fit_commitment: '核算可用时段', meeting_replies: '汇总小组回复', recheck_notice: '复查公开来源',
  check_submission: '检查提交材料', draft_submission_rules: '起草检查规则',
  extract_requirements: '读取材料要求', query_notices: '查询通知', campus_options: '查询校园选项',
  sync_school: '启动教务同步', list_memories: '查看记忆', update_memory: '更新记忆',
  query_assets: '查询个人材料',
  extract_memories: '整理可记住的信息',
}
const phases = {
  idle: '等待投喂',
  running: '执行中',
  reconnecting: '正在重连',
  disconnected: '连接中断',
  completed: '已完成',
  cancelled: '已取消',
  error: '执行中止',
}
export function Download({ result }: { result: Extract<Outcome, { kind: 'export' }> }) {
  return (
    <a
      className="primary download"
      href={API_ORIGIN + '/api/exports/' + encodeURIComponent(result.export_id)}
    >
      下载申报材料
    </a>
  )
}
function value(v: unknown): React.ReactNode {
  if (v == null) return '空'
  if (Array.isArray(v)) return v.map(String).join('、')
  if (typeof v === 'object') {
    const row = v as Record<string, unknown>
    if ('preview' in row)
      return (
        <>
          {row.asset_title ? String(row.asset_title) + ' / ' : ''}
          {String(row.field)} · <b>{String(row.preview)}</b>
        </>
      )
    if ('start' in row && 'end' in row)
      return (
        <>
          {campusTime(String(row.start))} 至 {campusTime(String(row.end))}
        </>
      )
    if ('action' in row)
      return (
        <>
          {String(row.action)}（{String(row.minutes)} 分钟）
        </>
      )
    return JSON.stringify(v)
  }
  return typeof v === 'string' && /^\d{4}-\d\d-\d\dT/.test(v) ? campusTime(v) : String(v)
}
export function RunDetails({ run, showText = true }: { run: AgentRun; showText?: boolean }) {
  const { view } = run
  const status = view.approval ? '等待审批' : phases[view.phase]
  return (
    <>
      <div className="trace-status" aria-live="polite">
        <i className={'light ' + (view.approval ? 'pending' : view.phase)} />
        {status}
      </div>
      {view.phase === 'idle' && <p className="muted">提交后可以在这里跟进每一步，查看写入前的变更。</p>}
      {view.approval && (
        <section className="approval" aria-label="操作审批" aria-live="polite">
          <h3>{view.approval.summary}</h3>
          <ul>
            {view.approval.diff.map((d, i) => (
              <li key={i}>
                <strong>{d.field}</strong>
                {d.before != null && <div className="before">原值 · {value(d.before)}</div>}
                <div>{d.after == null ? '移除' : value(d.after)}</div>
              </li>
            ))}
          </ul>
          <div className="button-row">
            <button
              className="primary"
              disabled={run.deciding}
              onClick={() => void run.decide('confirm')}
            >
              确认执行
            </button>
            <button
              className="secondary"
              disabled={run.deciding}
              onClick={() => void run.decide('cancel')}
            >
              取消操作
            </button>
          </div>
        </section>
      )}
      {view.steps.length > 0 && (
        <div className="plan">
          <h3>行动计划</h3>
          <ol>
            {view.steps.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ol>
        </div>
      )}
      {view.calls.length > 0 && (
        <ol className="trace-list">
          {view.calls.map((c) => (
            <li key={c.id}>
              <strong>{tools[c.tool] || c.tool}</strong>
              <small>{c.summary || '处理中…'}</small>
            </li>
          ))}
        </ol>
      )}
      {showText && view.text && (
        <AssistantMarkdown text={view.result?.kind === 'export' ? '申报材料已打包。' : view.text} />
      )}
      {showText && view.result?.kind === 'export' && <Download result={view.result} />}
      {view.message && <p role="alert">{view.message}</p>}
      {view.phase === 'disconnected' && (
        <button className="secondary" onClick={run.reconnect}>
          重新连接执行流
        </button>
      )}
    </>
  )
}

type DrawerProps = {
  run: AgentRun
  open: boolean
  collapsed: boolean
  close: () => void
  mode: 'chat' | 'trace'
  select: (mode: 'chat' | 'trace') => void
  children: React.ReactNode
}
export function RunDrawer({ run, open, collapsed, close, mode, select, children }: DrawerProps) {
  const query = '(max-width: 850px)'
  const [narrow, setNarrow] = useState(() => matchMedia(query).matches)
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const media = matchMedia(query)
    const change = () => setNarrow(media.matches)
    media.addEventListener('change', change)
    return () => media.removeEventListener('change', change)
  }, [])
  useEffect(() => {
    if (narrow && open) dialog.current?.showModal()
  }, [narrow, open])
  const content = (
    <aside
      className="trace assistant-pane"
      aria-label={mode === 'trace' ? 'Agent 执行记录' : '连续对话'}
    >
      <header className="pane-head">
        <h2>
          <i className="trace-ring" aria-hidden="true" />
          校园助手
        </h2>
        <button onClick={close} aria-label={narrow ? '关闭执行记录' : '收起助手'} title="收起助手">
          ×
        </button>
      </header>
      <nav className="pane-tabs" aria-label="助手视图">
        <button aria-pressed={mode === 'chat'} onClick={() => select('chat')}>
          对话
        </button>
        <button aria-pressed={mode === 'trace'} onClick={() => select('trace')}>
          执行记录
        </button>
      </nav>
      <div hidden={mode !== 'chat'} className="chat-body">
        {children}
      </div>
      {mode === 'trace' && (
        <div className="trace-body">
          <RunDetails run={run} />
        </div>
      )}
    </aside>
  )
  if (!narrow) return collapsed ? null : content
  if (!open) return null
  return (
    <dialog className="mobile-drawer" aria-label="执行与审批" ref={dialog} onCancel={close}>
      {content}
    </dialog>
  )
}
