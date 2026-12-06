import { useEffect, useRef, useState } from 'react'
import { api, explain, json } from '../api/client'
import { loadLabels } from '../api/data'
import type { Block } from '../types/api'

function campusInput(instant: string) {
  return new Date(Date.parse(instant) + 8 * 3_600_000).toISOString().slice(0, 16)
}
export function FixedBlockDialog({
  block,
  day,
  close,
  saved,
}: {
  block: Block | null
  day: string
  close: () => void
  saved: (day: string) => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const [id] = useState(() => block?.id ?? crypto.randomUUID())
  const [kind, setKind] = useState(block?.kind ?? 'class')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    ref.current?.showModal()
  }, [])
  return (
    <dialog ref={ref} onCancel={close} aria-labelledby="block-title">
      <form
        onSubmit={async (e) => {
          e.preventDefault()
          const fields = new FormData(e.currentTarget)
          const value = (k: string) => String(fields.get(k) ?? '').trim()
          const start = value('start'),
            end = value('end')
          if (end <= start) {
            setError('结束时间应晚于开始时间。')
            return
          }
          setSaving(true)
          setError('')
          try {
            await api(
              '/schedule/blocks/' + id,
              json('PUT', {
                id,
                kind,
                title: value('title'),
                cognitive_load: value('load'),
                start: start + ':00+08:00',
                end: end + ':00+08:00',
                credits: kind === 'class' && value('credits') ? Number(value('credits')) : null,
                course_id: kind === 'class' ? block?.course_id : null,
              }),
            )
            saved(start.slice(0, 10))
          } catch (e) {
            setError(explain(e))
          } finally {
            setSaving(false)
          }
        }}
      >
        <div className="section-heading">
          <h2 id="block-title">课程与考试</h2>
          <button type="button" onClick={close} aria-label="关闭时段">
            ×
          </button>
        </div>
        <p className="muted">按北京时间录入一个固定时段，排程和负载推演都会计入。</p>
        <div className="fields">
          <label className="wide">
            名称
            <input autoFocus name="title" required defaultValue={block?.title} />
          </label>
          <label>
            类型
            <select value={kind} onChange={(e) => setKind(e.target.value as Block['kind'])}>
              <option value="class">课程</option>
              <option value="exam">考试</option>
            </select>
          </label>
          <label>
            认知负荷
            <select name="load" defaultValue={block?.cognitive_load ?? 'medium'}>
              {Object.entries(loadLabels).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label>
            开始时间
            <input
              type="datetime-local"
              required
              name="start"
              defaultValue={block ? campusInput(block.start) : day + 'T09:00'}
            />
          </label>
          <label>
            结束时间
            <input
              type="datetime-local"
              required
              name="end"
              defaultValue={block ? campusInput(block.end) : day + 'T10:00'}
            />
          </label>
          {kind === 'class' && (
            <label>
              学分（选填）
              <input
                type="number"
                step="any"
                min="0"
                max="40"
                name="credits"
                defaultValue={block?.credits ?? ''}
              />
            </label>
          )}
        </div>
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={saving}>
          保存时段
        </button>
      </form>
    </dialog>
  )
}
