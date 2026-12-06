import { useState } from 'react'
import { API_ORIGIN } from '../api/client'
import { campusDate } from '../api/data'
import type { LocalControl, Outcome } from '../types/api'
import { SubmissionControl } from '../pages/CampusTools'
import { LedgerImport } from '../pages/Life'
import { ModelSettings } from '../pages/ModelSettings'
import { AcademicRecords } from './AcademicRecords'
import { SchoolSync } from './SchoolSync'
import { Download } from './RunDrawer'

const names: Record<LocalControl, string> = {
  model_settings: '模型设置', profile: '编辑个人资料', school_sync: '同步或导入教务信息',
  academic_records: '查看考试与成绩', submission_check: '检查提交材料', ledger_import: '导入流水 CSV',
  ledger_csv: '下载月度账本', opportunity_ics: '下载机会日历',
}
export function ChatAction({ result, refresh, profile, revision }: {
  result: Outcome; refresh: () => void; profile: () => void; revision: number
}) {
  const [open, setOpen] = useState(false)
  if (result.kind === 'actions') return <>{result.items.map((item, i) =>
    <ChatAction key={i} result={item} refresh={refresh} profile={profile} revision={revision} />)}</>
  if (result.kind === 'write_receipt') return <p className="memory-card" aria-label="操作回执">{result.summary}</p>
  if (result.kind === 'submission_report') return <details className="memory-card">
    <summary>查看本机材料检查结果（{result.checks.length} 项）</summary>
    {result.checks.map((c, i) => <p key={i}><strong>{c.status} · {c.rule}</strong><br />{c.detail} {c.evidence}</p>)}
  </details>
  if (result.kind === 'export') return <Download result={result} />
  if (result.kind === 'missing') return <p>还缺：{result.items.join('、')}</p>
  if (result.kind === 'simulation') return <p>推演后的每周自习余量：{result.report.scenario.weekly_free_study_hours} 小时</p>
  if (result.kind === 'course_load_update') return <section className="memory-card" aria-label="课表写入回执">
    <strong>已写入课表 · {result.changes.length} 门课</strong>
    {result.changes.map((c, i) => <p key={i}>{c.field} · {c.before} → {c.after}</p>)}
    {result.unresolved.map(note => <small key={note}>{note}</small>)}
  </section>
  if (result.kind !== 'local_control') return null
  const action = result.control
  if (action === 'ledger_csv' || action === 'opportunity_ics') {
    const path = action === 'ledger_csv' ? '/ledger.csv?month=' + (result.month || campusDate()).slice(0, 7) + '-01' : '/calendar.ics'
    return <a className="secondary download" href={API_ORIGIN + '/api/life' + path}>{names[action]}</a>
  }
  if (action === 'profile') return <button className="secondary" onClick={profile}>{names[action]}</button>
  return <section className="chat-local native-work">
    <button className="secondary" aria-expanded={open} onClick={() => setOpen(!open)}>
      {open ? '收起' : '打开'}{names[action]}
    </button>
    {open && <>
      {action === 'model_settings' && <ModelSettings />}
      {action === 'school_sync' && <SchoolSync busy={false} onSaved={refresh} />}
      {action === 'academic_records' && <AcademicRecords revision={revision} />}
      {action === 'submission_check' && <SubmissionControl />}
      {action === 'ledger_import' && <LedgerImport refresh={refresh} />}
    </>}
  </section>
}
