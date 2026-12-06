import { useEffect, useState } from 'react'
import { api, explain, json } from '../api/client'
import {
  campusDate,
  campusTime,
  dayInterval,
  loadLabels,
  monday,
  shift,
  usePages,
  useResource,
} from '../api/data'
import type { Block, Notice, Schedule } from '../types/api'
import { FixedBlockDialog } from '../components/FixedBlockDialog'
import { SchoolSync } from '../components/SchoolSync'
import { AcademicRecords } from '../components/AcademicRecords'

export function Agenda({
  revision,
  refresh,
  busy,
  reschedule,
  onWeek,
}: {
  revision: number
  refresh: () => void
  busy: boolean
  reschedule: () => void
  onWeek: (week: string) => void
}) {
  const [week, setWeek] = useState(monday)
  useEffect(() => onWeek(week), [onWeek, week])
  const [err, setErr] = useState('')
  const [saving, setSaving] = useState('')
  const [editing, setEditing] = useState<Block | null>()
  const notices = usePages<Notice>('/notices', revision)
  const schedule = useResource<Schedule>(`/schedule?start=${week}&end=${shift(week, 7)}`, revision)
  const tasks = [...(schedule.data?.tasks ?? [])].sort(
    (a, b) => Date.parse(a.deadline) - Date.parse(b.deadline),
  )
  return (
    <>
      <section className="sheet">
        <div className="section-heading">
          <h2>通知情报</h2>
          <small className="tally">已过滤 {notices.archived ?? '—'} 条</small>
        </div>
        {notices.error && (
          <p role="alert">
            {notices.error} <button onClick={refresh}>重试</button>
          </p>
        )}
        {notices.data?.length === 0 && (
          <p className="empty">
            还没有与你相关的通知。把群里的原文贴到上方，办理顺序和截止时间会列在这里。
          </p>
        )}
        {notices.data?.map((n) => (
          <article key={n.id} className="notice">
            <h3>{n.title}</h3>
            <p className="muted">{n.relevance_reason}</p>
            <ol className="prereqs">
              {n.prerequisites.map((p, i) => (
                <li key={i}>
                  <strong>{p.action}</strong>
                  <small>建议提前 {p.suggested_lead_days} 天</small>
                  <p>原文「{p.evidence}」</p>
                </li>
              ))}
            </ol>
            <footer>
              {n.deadline ? (
                <>
                  <span>
                    正式截止 <b>{campusTime(n.deadline)}</b>
                  </span>
                  <button
                    className="text-btn"
                    onClick={() => setWeek(monday(campusDate(new Date(n.deadline!))))}
                  >
                    查看截止周
                  </button>
                </>
              ) : (
                '正式截止待核实'
              )}
            </footer>
          </article>
        ))}
        {notices.more && (
          <button className="secondary" onClick={notices.moreItems}>
            更多通知
          </button>
        )}
      </section>
      <section className="sheet">
        <div className="section-heading">
          <h2>精力日程</h2>
          <button className="secondary" disabled={busy} onClick={reschedule}>
            一键无痛重排
          </button>
        </div>
        <SchoolSync
          busy={busy}
          onSaved={(term) => {
            if (term && (week < term.start || week >= shift(term.start, term.weeks * 7))) setWeek(term.start)
            refresh()
          }}
        />
        <AcademicRecords revision={revision}/>
        <div className="week-nav">
          <button aria-label="上一周" onClick={() => setWeek(shift(week, -7))}>
            ‹
          </button>
          <b>
            {week} — {shift(week, 6).slice(5)}
          </b>
          <button aria-label="下一周" onClick={() => setWeek(shift(week, 7))}>
            ›
          </button>
          <button className="text-btn" onClick={() => setWeek(monday())}>
            本周
          </button>
        </div>
        {schedule.error && (
          <p role="alert">
            {schedule.error} <button onClick={refresh}>重试</button>
          </p>
        )}
        <ul className="week-grid" aria-label="一周日程">
          {Array.from({ length: 7 }, (_, i) => {
            const day = shift(week, i)
            const blocks = (schedule.data?.blocks || []).filter(
              (b) =>
                campusDate(new Date(b.start)) <= day &&
                campusDate(new Date(Date.parse(b.end) - 1)) >= day,
            )
            return (
              <li key={day} className={day === campusDate() ? 'today' : ''}>
                <small>周{'一二三四五六日'[i]}</small>
                <b>{day.slice(-2)}</b>
                {blocks.map((b) => (
                  <div
                    className={'block ' + (b.kind === 'preference' ? 'reserved' : b.cognitive_load)}
                    key={b.id}
                  >
                    {!b.school && (b.kind === 'class' || b.kind === 'exam') ? (
                      <button className="text-btn" disabled={busy} onClick={() => setEditing(b)}>
                        {b.title}
                      </button>
                    ) : (
                      <strong>{b.title}</strong>
                    )}
                    <small title={campusTime(b.start) + ' 至 ' + campusTime(b.end)}>
                      {dayInterval(b.start, b.end, day)} ·{' '}
                      {b.kind === 'preference' ? '固定安排' : loadLabels[b.cognitive_load]}
                    </small>
                    {b.school === 'suat' && (
                      <small title={b.teacher ?? undefined}>
                        深理工{b.location ? ' · ' + b.location : ''}
                      </small>
                    )}
                  </div>
                ))}
              </li>
            )
          })}
        </ul>
        {!!schedule.data?.conflicts.length && (
          <ul aria-label="日程冲突" className="missing">
            {schedule.data.conflicts.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        )}
        <button className="text-btn" disabled={busy} onClick={() => setEditing(null)}>
          录入课程或考试
        </button>
        {editing !== undefined && (
          <FixedBlockDialog
            block={editing}
            day={week === monday() ? campusDate() : week}
            close={() => setEditing(undefined)}
            saved={(day) => {
              setEditing(undefined)
              setWeek(monday(day))
              refresh()
            }}
          />
        )}
        <div aria-label="本周待办">
          <h3>本周待办</h3>
          {tasks.length === 0 && schedule.data && <p className="empty compact">这周还没有待办。</p>}
          {tasks.map((t) => (
            <label key={t.id} className="task">
              <input
                type="checkbox"
                checked={t.completed}
                disabled={busy || !!saving}
                onChange={async (e) => {
                  setSaving(t.id)
                  setErr('')
                  try {
                    await api(
                      '/tasks/' + t.id + '/completion',
                      json('PUT', { completed: e.target.checked }),
                    )
                    refresh()
                  } catch (e) {
                    setErr(explain(e))
                  } finally {
                    setSaving('')
                  }
                }}
              />
              <span>
                <strong>{t.title}</strong>
                <small>
                  {campusTime(t.deadline)} · {t.estimated_minutes} 分钟
                  {t.micro_starter && ' · 先做：' + t.micro_starter.action}
                </small>
              </span>
              <em className={'load ' + t.cognitive_load}>{loadLabels[t.cognitive_load]}</em>
            </label>
          ))}
        </div>
        {err && <p role="alert">{err}</p>}
      </section>
    </>
  )
}
