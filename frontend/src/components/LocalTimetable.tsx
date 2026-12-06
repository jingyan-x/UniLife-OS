import { useState } from 'react'
import '../../../integrations/suat/timetable.js'
import { explain } from '../api/client'

declare global {
  interface Window {
    unilifeReadSuatTimetable: (root: DocumentFragment) => string[][] | null
    unilifeReadAcademic: (
      kind: string,
      roots: DocumentFragment[],
      offline: boolean,
    ) => Record<string, string>[] | null
  }
}
export type LocalInput =
  | { csv: string; first_monday: string | null }
  | { resource: 'exams' | 'grades'; rows: Record<string, string>[] }
function inert(input: string) {
  if (input.length > 4 * 1024 * 1024) throw new Error('请选择 4 MiB 内的表格。')
  const template = document.createElement('template')
  template.innerHTML = input
  template.content
    .querySelectorAll('script,style,link,meta,iframe,object,embed,input,img,video,audio')
    .forEach((el) => el.remove())
  return template.content
}
function extractTable(input: string) {
  if (input.length > 4 * 1024 * 1024) throw new Error('请选择 4 MiB 内的课表。')
  if (!/<table[\s>]/i.test(input)) return { csv: input, first_monday: null }
  const content = inert(input)
  const rows = window.unilifeReadSuatTimetable(content)
  if (!rows?.length)
    throw new Error('没有识别到个人课表。请复制全部周次的课程表格或使用保存的课表 HTML。')
  const first = content.textContent?.match(/学期起始日期\s*[:：]\s*(\d{4}-\d{2}-\d{2})/)?.[1]
  return {
    csv: rows
      .map((row) => row.map((cell) => '"' + cell.replaceAll('"', '""') + '"').join(','))
      .join('\r\n'),
    first_monday: first ?? null,
  }
}
export function LocalTimetable({
  disabled,
  submit,
}: {
  disabled: boolean
  submit: (body: LocalInput) => Promise<void>
}) {
  const [input, setInput] = useState(''),
    [first, setFirst] = useState(''),
    [error, setError] = useState('')
  const [kind, setKind] = useState<'timetable' | 'exams' | 'grades'>('timetable'),
    [semester, setSemester] = useState('')
  return (
    <details>
      <summary>不用扩展，导入文件或粘贴表格</summary>
      <form
        className="native-form"
        onSubmit={async (e) => {
          e.preventDefault()
          setError('')
          try {
            if (kind === 'timetable') {
              const parsed = extractTable(input)
              await submit({ ...parsed, first_monday: first || parsed.first_monday })
            } else {
              const content = inert(input)
              if (
                kind === 'grades' &&
                semester &&
                content.querySelectorAll('table').length === 1 &&
                !content.querySelector('h3')
              ) {
                const h = document.createElement('h3')
                h.textContent = semester
                content.prepend(h)
              }
              const rows = window.unilifeReadAcademic(kind, [content], true)
              if (!rows?.length)
                throw new Error('未识别到所选表格，请核对表头。成绩表须带学期标题，单表可补填学期。')
              await submit({ resource: kind, rows })
            }
          } catch (e) {
            setError(explain(e))
          }
        }}
      >
        <label>
          导入表格类型
          <select
            value={kind}
            onChange={(e) => {
              setKind(e.target.value as typeof kind)
              setInput('')
              setError('')
            }}
          >
            <option value="timetable">个人课表</option>
            <option value="exams">考试信息</option>
            <option value="grades">我的成绩</option>
          </select>
        </label>
        <p className="muted">
          复制学校表格到下方，或选择另存的 HTML。课表也支持 CSV、TSV。HTML 只在本机解析，成绩按学期归档。
        </p>
        <label>
          表格文件
          <input
            type="file"
            accept={kind === 'timetable' ? '.html,.htm,.csv,.tsv' : '.html,.htm'}
            onChange={async (e) => {
              const file = e.target.files?.[0]
              if (file) {
                if (file.size > 4 * 1024 * 1024) {
                  setError('请选择 4 MiB 内的课表。')
                  return
                }
                try {
                  setInput(await file.text())
                  setError('')
                } catch (err) {
                  setError(explain(err))
                }
              }
            }}
          />
        </label>
        <label>
          表格内容
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onPaste={(e) => {
              const html = e.clipboardData.getData('text/html')
              if (html && /<table[\s>]/i.test(html)) {
                e.preventDefault()
                try {
                  if (kind !== 'timetable') {
                    setInput(html)
                    return
                  }
                  const parsed = extractTable(html)
                  setInput(parsed.csv)
                  if (parsed.first_monday) setFirst(parsed.first_monday)
                  setError('')
                } catch (err) {
                  setError(explain(err))
                }
              }
            }}
            required
          />
        </label>
        {kind === 'timetable' && (
          <label>
            第一周周一（文件已标注可留空）
            <input type="date" value={first} onChange={(e) => setFirst(e.target.value)} />
          </label>
        )}
        {kind === 'grades' && (
          <label>
            单表学期（已含标题可留空）
            <input
              value={semester}
              placeholder="2026-2027-1"
              onChange={(e) => setSemester(e.target.value)}
            />
          </label>
        )}
        {error && <p role="alert">{error}</p>}
        <button className="secondary" disabled={disabled || !input.trim()}>
          导入这份表格
        </button>
      </form>
    </details>
  )
}
