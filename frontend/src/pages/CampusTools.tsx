import { useState } from 'react'
import { api, json } from '../api/client'
import { campusTime, useResource } from '../api/data'
import { ActionForm, Input, Switches, num, useLifeSave, val } from './Life'
import type { AgentInput } from '../types/api'

interface Rule {
  group: string
  kind: string
  value: string
  evidence?: string
}
interface Options {
  campuses: Record<string, [number, string, string]>
  spans: string[]
  templates: Record<string, Rule[]>
  kinds: string[]
  groups: string[]
}
const tabs = [
  '交之前检查一下',
  '我们什么时候都空',
  '我现在赶得上吗',
  '健身与三餐',
  '接得下来吗',
] as const
export function CampusTools({
  refresh,
  start,
}: {
  refresh: () => void
  start: (input: AgentInput) => boolean
}) {
  const [tab, setTab] = useState<(typeof tabs)[number]>(tabs[0])
  const options = useResource<Options>('/campus/options', 0)
  return (
    <section className="sheet native-work">
      <h2>校园工具</h2>
      <Switches options={tabs} selected={tab} select={setTab} label="校园工具入口" />
      {options.error && <p role="alert">{options.error}</p>}
      {options.data && (
        <>
          {tab === tabs[0] ? (
            <Preflight options={options.data} />
          ) : tab === tabs[1] ? (
            <Meeting />
          ) : tab === tabs[2] ? (
            <Arrival options={options.data} />
          ) : tab === tabs[3] ? (
            <FitnessPlan refresh={refresh} />
          ) : (
            <Fit start={start} />
          )}
        </>
      )}
    </section>
  )
}
export function SubmissionControl() {
  const options = useResource<Options>('/campus/options', 0)
  return options.data ? <Preflight options={options.data} /> : <p>{options.error || '正在读取检查模板…'}</p>
}
function Preflight({ options }: { options: Options }) {
  const [text, setText] = useState(''),
    [rules, setRules] = useState<Rule[]>(options.templates['单份 PDF'])
  const [results, setResults] = useState<
    { rule: string; status: string; detail: string; evidence: string }[]
  >([])
  const [sourceNote, setSourceNote] = useState('')
  const change = (index: number, patch: Partial<Rule>) =>
    setRules((rows) => rows.map((r, i) => (i === index ? { ...r, ...patch } : r)))
  return (
    <>
      <h3>交之前检查一下</h3>
      <details>
        <summary>提取老师发的截图或 PDF 要求</summary>
        <ActionForm
          button="本机提取要求"
          submit={async (d) => {
            const r = await api<{ text: string; notices: string[] }>('/campus/requirements', {
              method: 'POST',
              body: d,
            })
            setText(r.text)
            setSourceNote(r.notices.join('；'))
          }}
        >
          <input
            aria-label="要求截图或 PDF"
            type="file"
            name="file"
            required
            accept=".pdf,.png,.jpg,.jpeg,.webp"
          />
        </ActionForm>
        <label>
          要求原文
          <textarea value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        {sourceNote && <p>{sourceNote}</p>}
        <ActionForm
          button="用模型起草规则"
          submit={async () => setRules(await api<Rule[]>('/campus/rules', json('POST', { text })))}
        />
      </details>
      <label>
        规则模板
        <select
          defaultValue="单份 PDF"
          onChange={(e) => setRules(options.templates[e.target.value].map((r) => ({ ...r })))}
        >
          {Object.keys(options.templates).map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
      </label>
      {rules.map((r, i) => (
        <div key={i} className="rule-row">
          <select
            aria-label={'材料组 ' + (i + 1)}
            value={r.group}
            onChange={(e) => change(i, { group: e.target.value })}
          >
            {options.groups.map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
          <select
            aria-label={'检查项 ' + (i + 1)}
            value={r.kind}
            onChange={(e) => change(i, { kind: e.target.value })}
          >
            {options.kinds.map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
          <input
            aria-label={'规则值 ' + (i + 1)}
            value={r.value}
            onChange={(e) => change(i, { value: e.target.value })}
          />
          <button
            aria-label={'移除规则 ' + (i + 1)}
            onClick={() => setRules(rules.filter((_, j) => i !== j))}
          >
            ×
          </button>
          {r.evidence && <small>{r.evidence}</small>}
        </div>
      ))}
      <button
        className="text-btn"
        disabled={rules.length >= 16}
        onClick={() => setRules([...rules, { group: '主文件', kind: 'PDF 总页数上限', value: '10' }])}
      >
        添加检查规则
      </button>
      <ActionForm
        button="开始检查"
        submit={async (d) => {
          d.set('rules', JSON.stringify(rules))
          d.set('scan', d.has('identity') ? 'true' : 'false')
          d.delete('identity')
          for (const k of ['main', 'support', 'body_start', 'body_end']) {
            const v = d.get(k)
            if (v === '' || (v instanceof File && !v.name)) d.delete(k)
          }
          setResults(await api('/campus/preflight', { method: 'POST', body: d }))
        }}
      >
        <div className="fields">
          <label>
            主文件
            <input type="file" name="main" multiple />
          </label>
          <label>
            支撑材料
            <input type="file" name="support" multiple />
          </label>
          <Input label="正文起始页（选填）" type="number" name="body_start" min="1" />
          <Input label="正文结束页（选填）" type="number" name="body_end" min="1" />
          <Input label="要排查的姓名（选填）" name="name" />
          <Input label="要排查的学号（选填）" name="student_id" />
        </div>
        <label>
          <input type="checkbox" name="identity" defaultChecked /> 检查姓名和学号泄露
        </label>
      </ActionForm>
      <ul aria-label="材料检查结果" className="record-list">
        {results.map((r, i) => (
          <li key={i}>
            <b>
              {r.status} · {r.rule}
            </b>
            <span>
              {r.detail} {r.evidence}
            </span>
          </li>
        ))}
      </ul>
    </>
  )
}
interface Poll {
  title: string
  minutes: number
  invitation: string
  slots: { start: string; busy: boolean }[]
  reply?: string
  participants?: number
  votes?: number[][]
  invalid?: number[]
}
function Meeting() {
  const [poll, setPoll] = useState<Poll>(),
    [code, setCode] = useState(''),
    [reply, setReply] = useState(''),
    [votes, setVotes] = useState<string[]>([])
  function show(p: Poll) {
    setPoll(p)
    setCode(p.invitation)
    setReply('')
    setVotes(p.slots.map((s) => (s.busy ? '不能来' : '待定')))
  }
  return (
    <>
      <h3>我们什么时候都空</h3>
      <ActionForm
        button="生成邀约码"
        submit={async (d) =>
          show(
            await api<Poll>(
              '/campus/invite',
              json('POST', {
                title: val(d, 'title'),
                minutes: num(d, 'minutes'),
                starts: val(d, 'starts').split('\n').filter(Boolean),
              }),
            ),
          )
        }
      >
        <div className="fields">
          <Input label="活动名称" name="title" required />
          <Input
            label="活动时长（分钟）"
            name="minutes"
            type="number"
            min="10"
            max="240"
            value={45}
            required
          />
        </div>
        <label>
          候选开始时间（北京时间，每行一个，至少两个）
          <textarea name="starts" required placeholder={'2027-03-08 14:00\n2027-03-09 15:00'} />
        </label>
      </ActionForm>
      <ActionForm
        button="读取邀约"
        submit={async () => show(await api<Poll>('/campus/replies', json('POST', { invitation: code })))}
      >
        <label>
          邀约码
          <textarea value={code} onChange={(e) => setCode(e.target.value)} />
        </label>
      </ActionForm>
      {poll && (
        <>
          <h3>
            {poll.title} · {poll.minutes} 分钟
          </h3>
          <ActionForm
            button="生成我的回填码"
            submit={async () => {
              const key = 'unilife.poll.participant'
              const person = localStorage.getItem(key) || crypto.randomUUID()
              localStorage.setItem(key, person)
              const r = await api<Poll>(
                '/campus/replies',
                json('POST', { invitation: poll.invitation, participant: person, votes }),
              )
              setReply(r.reply || '')
            }}
          >
            {poll.slots.map((s, i) => (
              <label className="inline-label" key={s.start}>
                {s.start} · {s.busy ? '日程有占用' : '日程空闲'}
                <select
                  value={votes[i]}
                  onChange={(e) => setVotes(votes.map((v, j) => (j === i ? e.target.value : v)))}
                >
                  {['可来', '待定', '不能来'].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </label>
            ))}
          </ActionForm>
          {reply && (
            <label>
              我的回填码
              <textarea readOnly value={reply} />
            </label>
          )}
          <ActionForm
            button="汇总大家的回填"
            submit={async (d) =>
              setPoll(
                await api(
                  '/campus/replies',
                  json('POST', {
                    invitation: poll.invitation,
                    replies: val(d, 'codes').split('\n').filter(Boolean),
                  }),
                ),
              )
            }
          >
            <label>
              收到的回填码（每行一个）
              <textarea name="codes" />
            </label>
          </ActionForm>
          {poll.votes?.map(([yes, maybe, no], i) => (
            <p key={i}>
              {poll.slots[i].start} · 可来 {yes} / 待定 {maybe} / 不能来 {no}
            </p>
          ))}
          {!!poll.invalid?.length && <p>未能识别第 {poll.invalid.join('、')} 行回填码。</p>}
        </>
      )}
    </>
  )
}
function campusNow() {
  return new Date(Date.now() + 8 * 3600_000).toISOString().slice(0, 16)
}
function Arrival({ options }: { options: Options }) {
  const [answer, setAnswer] = useState<{
    status: string
    latest_departure: string
    conservative_arrival: string
    walk: number[]
    area: number
  }>()
  return (
    <>
      <h3>我现在赶得上吗</h3>
      <ActionForm
        button="估算最晚出发时间"
        submit={async (d) =>
          setAnswer(
            await api(
              '/campus/arrival',
              json('POST', {
                campus: val(d, 'campus'),
                span: val(d, 'span'),
                speed: num(d, 'speed'),
                trips: num(d, 'trips'),
                activity: num(d, 'activity'),
                buffer: num(d, 'buffer'),
                start: val(d, 'start'),
                deadline: val(d, 'due') || null,
              }),
            ),
          )
        }
      >
        <div className="fields">
          <label>
            校区
            <select name="campus">
              {Object.entries(options.campuses).map(([k, [area]]) => (
                <option key={k} value={k}>
                  {k} · {area.toFixed(2)} 万㎡
                </option>
              ))}
            </select>
          </label>
          <label>
            路程范围
            <select name="span">
              {options.spans.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
          <Input
            label="步速（米/分钟）"
            type="number"
            name="speed"
            value={75}
            min="30"
            max="140"
            required
          />
          <label>
            路程
            <select name="trips">
              <option value="1">单程</option>
              <option value="2">往返</option>
            </select>
          </label>
          <Input label="办事时长（分钟）" name="activity" type="number" value={0} min="0" required />
          <Input label="缓冲分钟" name="buffer" type="number" value={5} min="0" required />
          <Input
            label="出发时间（北京）"
            name="start"
            type="datetime-local"
            value={campusNow()}
            required
          />
          <Input label="最晚到达（留空取下一门课）" name="due" type="datetime-local" />
        </div>
      </ActionForm>
      {answer && (
        <div className="calculation">
          <h3>{answer.status}</h3>
          <p>
            预计步行 {answer.walk.join('–')} 分钟。最晚 {campusTime(answer.latest_departure)}{' '}
            出发，保守到达时间为 {campusTime(answer.conservative_arrival)}。
          </p>
        </div>
      )}
    </>
  )
}
function FitnessPlan({ refresh }: { refresh: () => void }) {
  const [estimate, setEstimate] = useState<Record<string, unknown>>(),
    [saved, setSaved] = useState(false)
  const save = useLifeSave(refresh)
  return (
    <>
      <h3>健身与三餐</h3>
      <ActionForm
        button="计算成人参考范围"
        submit={async (d) =>
          setEstimate(
            await api(
              '/life/estimates',
              json('POST', {
                age: num(d, 'age'),
                height: num(d, 'height'),
                weight: num(d, 'weight'),
                sex: val(d, 'sex'),
                activity: val(d, 'activity'),
                waist: num(d, 'waist'),
              }),
            ),
          )
        }
      >
        <div className="fields">
          <Input label="年龄（18 岁及以上）" name="age" type="number" min="18" required />
          <Input label="身高（cm）" name="height" type="number" step=".1" required />
          <Input label="体重（kg）" name="weight" type="number" step=".1" required />
          <Input label="腰围（cm，选填）" name="waist" type="number" step=".1" />
          <label>
            公式用性别
            <select name="sex">
              <option>男</option>
              <option>女</option>
            </select>
          </label>
          <label>
            平日活动量
            <select name="activity">
              {['久坐', '轻活动', '中等活动', '高活动'].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
        </div>
      </ActionForm>
      {estimate && (
        <p className="calculation">
          BMI {String(estimate.BMI)} · 维持摄入估计 {String(estimate['维持估计_kcal']).replace(',', '–')}{' '}
          kcal / 日　{estimate['体脂率'] != null && '体脂估计 ' + estimate['体脂率'] + '%（围度估算）'}
        </p>
      )}
      <ActionForm
        button="保存训练与三餐安排"
        submit={async (d) => {
          const training = val(d, 'slots')
            .split('\n')
            .map((s) => {
              const [start, sport, minutes] = s.split('|').map((x) => x.trim())
              return { start, sport, minutes: Number(minutes) }
            })
          await save({
            kind: 'training_plan',
            target: num(d, 'target'),
            shares: val(d, 'shares').split(/[,，]/).map(Number),
            training,
          })
          setSaved(true)
        }}
      >
        <div className="fields">
          <Input
            label="自己确认的每日摄入目标（kcal）"
            name="target"
            type="number"
            min="1200"
            max="5000"
            required
          />
          <Input label="早、午、晚占比（%）" name="shares" value="30,40,30" required />
        </div>
        <label>
          未来 28 天内一周训练（每行：开始时间 | 项目 | 分钟）
          <textarea name="slots" placeholder="2027-03-08 18:00 | 快走 | 30" required />
        </label>
      </ActionForm>
      <p className="muted">
        {saved
          ? '已保存，可在「生活记录 → 健康与训练」查看。'
          : '也可以在右侧和助手讨论目标，让它核对课表并提出训练与三餐安排。'}
      </p>
    </>
  )
}
function Fit({ start }: { start: (input: AgentInput) => boolean }) {
  const [result, setResult] = useState<{ blocks: { start: string; end: string }[]; reason?: string }>(),
    [task, setTask] = useState('')
  return (
    <>
      <h3>接得下来吗</h3>
      <ActionForm
        button="对照日程试排"
        submit={async (d) => {
          const title = val(d, 'title'),
            due = val(d, 'due'),
            minutes = num(d, 'minutes')
          setResult(await api('/campus/fit', json('POST', { title, due, minutes })))
          setTask('帮我排入「' + title + '」，截止 ' + due + '，预计 ' + minutes + ' 分钟。')
        }}
      >
        <div className="fields">
          <Input label="待准备的事项" name="title" required />
          <Input label="准备时长（分钟）" type="number" name="minutes" min="5" max="240" required />
          <Input label="首个截止时间" type="datetime-local" name="due" required />
        </div>
      </ActionForm>
      {result && (
        <div className="calculation">
          {result.reason ||
            result.blocks.map((b) => (
              <p key={b.start}>
                {campusTime(b.start)} 至 {campusTime(b.end)}
              </p>
            ))}
          {!!result.blocks.length && (
            <button className="secondary" onClick={() => start({ text: task })}>
              交给助手确认排程
            </button>
          )}
        </div>
      )}
    </>
  )
}
