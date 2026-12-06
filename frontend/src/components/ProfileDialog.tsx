import { useEffect, useRef, useState } from 'react'
import { api, explain, json } from '../api/client'
import type { Profile } from '../types/api'

export function ProfileDialog({
  profile,
  close,
  saved,
}: {
  profile: Profile | null
  close: () => void
  saved: (p: Profile) => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    ref.current?.showModal()
  }, [])
  return (
    <dialog ref={ref} aria-labelledby="profile-title" onCancel={close}>
      <form
        onSubmit={async (e) => {
          e.preventDefault()
          const data = new FormData(e.currentTarget)
          const val = (key: string) => String(data.get(key) ?? '').trim()
          setSaving(true)
          setError('')
          try {
            saved(
              await api<Profile>(
                '/profile',
                json('PUT', {
                  id: profile?.id ?? crypto.randomUUID(),
                  college: val('college'),
                  grade: val('grade'),
                  major: val('major'),
                  daily_energy_budget: Number(val('budget')),
                  goals: val('goals')
                    .split(/[,，、\n]/)
                    .map((s) => s.trim())
                    .filter(Boolean),
                  political_affiliation: val('affiliation') || null,
                  name: val('name') || null,
                  student_id: val('id') || null,
                }),
              ),
            )
          } catch (e) {
            setError(explain(e))
          } finally {
            setSaving(false)
          }
        }}
      >
        <div className="section-heading">
          <h2 id="profile-title">个人资料</h2>
          <button type="button" onClick={close} aria-label="关闭资料">
            ×
          </button>
        </div>
        <p className="muted">学院和年级用于筛选通知，每日精力预算用于安排任务。</p>
        <div className="fields">
          <label>
            学院
            <input required name="college" defaultValue={profile?.college} />
          </label>
          <label>
            年级
            <input required name="grade" defaultValue={profile?.grade} />
          </label>
          <label>
            专业
            <input required name="major" defaultValue={profile?.major} />
          </label>
          <label>
            每日精力预算（加权分钟）
            <input
              type="number"
              name="budget"
              min="0"
              required
              defaultValue={profile?.daily_energy_budget ?? 360}
            />
          </label>
          <label className="wide">
            当前目标（选填，逗号分隔）
            <input name="goals" defaultValue={profile?.goals.join('，')} />
          </label>
        </div>
        <details>
          <summary>匹配资格与附件命名（选填）</summary>
          <div className="fields">
            <label>
              姓名
              <input name="name" defaultValue={profile?.name || ''} />
            </label>
            <label>
              学号
              <input name="id" defaultValue={profile?.student_id || ''} />
            </label>
            <label>
              政治面貌
              <input name="affiliation" defaultValue={profile?.political_affiliation || ''} />
            </label>
          </div>
        </details>
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={saving}>
          {saving ? '正在保存…' : '保存资料'}
        </button>
      </form>
    </dialog>
  )
}
