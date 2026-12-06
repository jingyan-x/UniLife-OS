import { useEffect, useState } from 'react'
import { api, explain, json } from '../api/client'
import { loadLabels, monday } from '../api/data'
import type { Addition, Load, Metrics, Outcome, Scenario, Simulation as Report } from '../types/api'

const course: Addition = {
  title: '新增课程',
  weekly_contact_minutes: 120,
  weekly_study_minutes: 180,
  cognitive_load: 'high',
  duration_weeks: 1,
}
const contest: Addition = {
  title: '备赛',
  weekly_contact_minutes: 0,
  weekly_study_minutes: 240,
  cognitive_load: 'medium',
  duration_weeks: 4,
}
const metrics: [keyof Metrics, string, string, number][] = [
  ['weekly_free_study_hours', '每周自习余量', '小时', 98],
  ['high_load_days', '高负荷天数', '天', 7],
  ['weekly_rest_hours', '睡眠与休息余量', '小时', 56],
]
type Result = Extract<Outcome, { kind: 'simulation' }>
export function Simulation({
  result,
  busy,
  hasProfile,
  advise,
  revision,
  onWeek,
}: {
  result?: Result
  busy: boolean
  hasProfile: boolean
  advise: (v: Scenario) => void
  revision: number
  onWeek: (week: string) => void
}) {
  const [scenario, setScenario] = useState<Scenario>(
    () => result?.request ?? { week_start: monday(), additions: [course] },
  )
  const [preview, setPreview] = useState<{ key: string; report?: Report; error?: string }>()
  useEffect(() => onWeek(scenario.week_start), [onWeek, scenario.week_start])
  const [retry, setRetry] = useState(0)
  const key = JSON.stringify(scenario)
  const sameResult =
    result &&
    JSON.stringify(result.request.additions.map(normalize)) ===
      JSON.stringify(scenario.additions.map(normalize)) &&
    scenario.week_start === result.request.week_start
  useEffect(() => {
    if (!hasProfile || sameResult) return
    const c = new AbortController()
    const timer = setTimeout(() => {
      api<Report>('/simulate?include_advice=false', {
        ...json('POST', JSON.parse(key)),
        signal: c.signal,
      })
        .then((report) => {
          if (!c.signal.aborted) setPreview({ key, report })
        })
        .catch((e) => {
          if (!c.signal.aborted) setPreview({ key, error: explain(e) })
        })
    }, 220)
    return () => {
      clearTimeout(timer)
      c.abort()
    }
  }, [key, retry, hasProfile, revision, sameResult])
  const report = sameResult ? result.report : preview?.key === key ? preview.report : undefined
  function update(index: number, patch: Partial<Addition>) {
    setScenario((s) => ({
      ...s,
      additions: s.additions.map((a, i) => (i === index ? { ...a, ...patch } : a)),
    }))
  }
  return (
    <section className="sheet simulate">
      <div className="section-heading">
        <h2>学业负载推演</h2>
        <small className="tally">只读试算</small>
      </div>
      <p className="muted">如果再选一门课，或者开始备赛，这周还剩多少时间？</p>
      <fieldset disabled={busy}>
        <label className="week-input">
          推演周
          <input
            type="date"
            value={scenario.week_start}
            onChange={(e) => {
              if (e.target.value) setScenario({ ...scenario, week_start: monday(e.target.value) })
            }}
          />
        </label>
        {scenario.additions.map((a, i) => (
          <div key={i} className="addition">
            <div className="section-heading">
              <h3>{a.title}</h3>
              {scenario.additions.length > 1 && (
                <button
                  className="text-btn"
                  aria-label={'移除' + a.title}
                  onClick={() =>
                    setScenario({ ...scenario, additions: scenario.additions.filter((_, j) => i !== j) })
                  }
                >
                  移除
                </button>
              )}
            </div>
            {(['weekly_contact_minutes', 'weekly_study_minutes'] as const).map((k, j) => {
              const label = j ? '每周课外投入' : '每周固定投入'
              return (
                <label key={k} className="slider">
                  <span>
                    {label}
                    <b>{a[k] / 60} 小时</b>
                  </span>
                  <input
                    type="range"
                    aria-label={label}
                    min="0"
                    max={Math.max(2400, a[k])}
                    step="30"
                    value={a[k]}
                    onChange={(e) => update(i, { [k]: Number(e.target.value) })}
                  />
                </label>
              )
            })}
            <label className="inline-label">
              认知负荷
              <select
                value={a.cognitive_load}
                onChange={(e) => update(i, { cognitive_load: e.target.value as Load })}
              >
                {Object.entries(loadLabels).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </label>
          </div>
        ))}
        {!scenario.additions.some((a) => a.title === '备赛') && (
          <button
            className="text-btn"
            onClick={() => setScenario({ ...scenario, additions: [...scenario.additions, contest] })}
          >
            ＋ 加上备赛
          </button>
        )}
      </fieldset>
      {!hasProfile ? (
        <p className="empty">请先填写个人资料中的每日精力预算。</p>
      ) : report ? (
        <>
          <div className="section-heading comparison">
            <h3>这周的变化</h3>
            <small>原安排 → 新安排</small>
          </div>
          <div className="metrics">
            {metrics.map(([k, label, unit, max]) => (
              <div key={k} aria-label={label}>
                <small>{label}</small>
                <p>
                  {report.baseline[k]} <span>→</span> <b>{report.scenario[k]}</b> {unit}
                </p>
                <div className="bars" aria-hidden="true">
                  <i style={{ width: (report.baseline[k] / max) * 100 + '%' }} />
                  <i style={{ width: (report.scenario[k] / max) * 100 + '%' }} />
                </div>
                <small>
                  {report.delta[k] > 0 ? '+' : ''}
                  {report.delta[k]} {unit}
                </small>
              </div>
            ))}
          </div>
          <details>
            <summary>计算假设</summary>
            <ul className="assumptions">
              {report.assumptions.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
          </details>
          {report.advice && <blockquote>{report.advice}</blockquote>}
          {sameResult && !report.advice && (
            <p className="muted">模型建议暂不可用，以上数值已完成计算。</p>
          )}
          <button className="primary" disabled={busy} onClick={() => advise(scenario)}>
            听取取舍建议
          </button>
        </>
      ) : preview?.key === key && preview.error ? (
        <p role="alert">
          {preview.error} <button onClick={() => setRetry((v) => v + 1)}>重试</button>
        </p>
      ) : (
        <p className="empty">正在计算本周余量…</p>
      )}
    </section>
  )
}
function normalize(a: Addition) {
  return [
    a.title,
    a.weekly_contact_minutes,
    a.weekly_study_minutes,
    a.cognitive_load,
    a.duration_weeks,
    a.credits ?? null,
  ]
}
