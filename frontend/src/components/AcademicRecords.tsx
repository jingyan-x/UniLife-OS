import { useState } from 'react'
import { useResource } from '../api/data'
interface AcademicData {
  exams: {
    id: string
    course: string
    day: string
    start: string
    end: string
    location: string
    seat: string
    status: string
  }[]
  grades: { id: string; term: string; course: string; credits: string; point: string; grade: string }[]
}
function Records({ revision }: { revision: number }) {
  const { data, error } = useResource<AcademicData>('/schools/suat/records', revision)
  if (error) return <p role="alert">{error}</p>
  if (!data) return <p>正在读取本机记录…</p>
  return (
    <>
      <h3>考试安排</h3>
      {!data.exams.length && <p className="muted">尚无已导入的考试。</p>}
      <ul className="record-list">
        {data.exams.map((e) => (
          <li key={e.id}>
            <b>{e.course}</b>
            <span>
              {e.day} {e.start.slice(0, 5)}–{e.end.slice(0, 5)} · {e.location}{' '}
              {e.seat && '· 座位 ' + e.seat} {e.status}
            </span>
          </li>
        ))}
      </ul>
      <h3>成绩记录</h3>
      {!data.grades.length && <p className="muted">尚无已导入的成绩。</p>}
      <ul className="record-list">
        {data.grades.map((g) => (
          <li key={g.id}>
            <span>
              {g.term} · {g.course}
            </span>
            <b>
              {g.grade || '未公布'}　{g.credits && g.credits + ' 学分'}　{g.point && '绩点 ' + g.point}
            </b>
          </li>
        ))}
      </ul>
    </>
  )
}
export function AcademicRecords({ revision }: { revision: number }) {
  const [open, setOpen] = useState(false)
  return (
    <details onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>查看本机考试与成绩</summary>
      {open && <Records revision={revision} />}
    </details>
  )
}
