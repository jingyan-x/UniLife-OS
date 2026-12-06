import { useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { campusDate, campusTime, dayInterval, loadLabels } from '../api/data'
import type { Block } from '../types/api'
import { clock, layoutWeek, type CalendarEntry } from './weekLayout'

const weekdays = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
const kinds = { class: '课程', exam: '考试', task: '任务', buffer: '缓冲', preference: '固定安排' }
const pendingLoad = (b: Block, reason?: string) => b.kind === 'class' && !!b.school && !reason
function loadText(b: Block, reason?: string) {
  if (pendingLoad(b, reason)) return '负荷待评估'
  return b.kind === 'preference' ? '固定安排' : loadLabels[b.cognitive_load]
}

function EntryDetails({ entry, day, reason, close }: { entry: CalendarEntry; day: string; reason?: string; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => { dialog.current?.showModal() }, [])
  const block = entry.blocks[0]
  return (
    <dialog ref={dialog} aria-labelledby="calendar-detail-title" onCancel={close} className="calendar-detail">
      <div className="section-heading">
        <h2 id="calendar-detail-title">{block.title}</h2>
        <button type="button" aria-label="关闭" onClick={close}>×</button>
      </div>
      <p>{day} · {kinds[block.kind]}{block.kind !== 'preference' && ' · ' + loadText(block, reason)}</p>
      {(block.location || block.teacher) && <p>{[block.location, block.teacher].filter(Boolean).join(' · ')}</p>}
      {block.school && <p className="muted">{block.school === 'suat' ? '深圳理工大学教务' : block.school}</p>}
      {block.course_type && <p>课程性质 · {block.course_type}</p>}
      {reason && <p>负荷依据 · {reason}</p>}
      {campusDate(new Date(block.start)) !== campusDate(new Date(Date.parse(block.end) - 1)) &&
        <p>{campusTime(block.start)} 至 {campusTime(block.end)}</p>}
      <ol aria-label="原始时段">
        {entry.blocks.map((part, i) => {
          const gap = i ? (Date.parse(part.start) - Date.parse(entry.blocks[i - 1].end)) / 60000 : 0
          return <li key={part.id}>
            {gap > 0 && <small>课间 {gap} 分钟</small>}
            <b>{dayInterval(part.start, part.end, day)}</b>
            {entry.blocks.length > 1 && <span>第 {i + 1} 段</span>}
          </li>
        })}
      </ol>
    </dialog>
  )
}

export function WeekCalendar({ week, blocks, reasons, busy, edit }: {
  week: string; blocks?: Block[]; reasons?: Record<string, string>; busy: boolean; edit: (block: Block) => void
}) {
  const { days, startHour, endHour } = useMemo(() => layoutWeek(week, blocks ?? []), [week, blocks])
  const [selected, setSelected] = useState<{ date: string; id: string }>()
  const detail = selected && days.find(day => day.date === selected.date)?.entries.find(entry =>
    entry.blocks.some(block => block.id === selected.id))
  const today = campusDate()
  const hours = endHour - startHour
  const hasEntries = days.some(day => day.entries.length)
  return <>
    <div className="week-calendar" role="region" aria-label="一周日程" tabIndex={0}>
      <div className={'calendar-sheet' + (hasEntries ? '' : ' calendar-empty')}
        style={{ '--hours': hours } as CSSProperties}>
        <div className="calendar-head">
          <span className="calendar-corner" title="北京时间">时间</span>
          {days.map(({ date }, i) => (
            <div key={date} className={date === today ? 'current-day' : ''} aria-current={date === today ? 'date' : undefined}>
              <small>{weekdays[i]}</small><b>{date.slice(-2)}</b>
            </div>
          ))}
        </div>
        {hasEntries && <div className="calendar-body">
          <div className="calendar-axis" aria-hidden="true">
            {Array.from({ length: hours + 1 }, (_, i) => (
              <small key={i} style={{ top: (100 * i / hours) + '%' }}>{clock((startHour + i) * 60)}</small>
            ))}
          </div>
          {days.map(({ date, entries }, i) => (
            <div key={date} className="calendar-day" role="group" aria-label={weekdays[i] + ' ' + date}>
              {entries.map(entry => {
                const block = entry.blocks[0]
                const editable = !block.school && (block.kind === 'class' || block.kind === 'exam')
                const range = clock(entry.start) + '–' + clock(entry.end)
                const reason = block.school && block.course_id ? reasons?.[block.course_id] : undefined
                const load = loadText(block, reason)
                const color = pendingLoad(block, reason) ? 'unrated' : block.kind === 'preference' ? 'reserved' : block.cognitive_load
                const tip = [block.title, range, block.location, block.teacher, load].filter(Boolean).join(' · ')
                return (
                  <button type="button" key={block.id} title={tip} disabled={busy && editable}
                    className={'calendar-event ' + color + (entry.end - entry.start <= 40 ? ' compact-event' : '')}
                    style={{
                      top: ((entry.start / 60 - startHour) / hours * 100) + '%',
                      height: ((entry.end - entry.start) / (hours * 60) * 100) + '%',
                      left: 'calc(' + entry.lane / entry.lanes * 100 + '% + 2px)',
                      width: 'calc(' + 100 / entry.lanes + '% - 4px)',
                    }}
                    onClick={() => editable ? edit(block) : setSelected({ date, id: block.id })}>
                    <strong>{block.title}</strong>
                    <small>{range}</small>
                    {block.location && <small>{block.location}</small>}
                    <small>{entry.blocks.length > 1 ? entry.blocks.length + ' 节 · ' : ''}{load}</small>
                  </button>
                )
              })}
            </div>
          ))}
        </div>}
      </div>
      {!hasEntries && <p className="empty compact">{blocks ? '本周暂无已排时段。' : '正在读取日程…'}</p>}
    </div>
    {detail && selected && <EntryDetails day={selected.date} entry={detail}
      reason={reasons?.[detail.blocks[0].course_id ?? '']} close={() => setSelected(undefined)} />}
  </>
}
