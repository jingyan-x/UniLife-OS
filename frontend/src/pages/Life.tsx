import { useRef, useState, type ReactNode } from 'react'
import { api, API_ORIGIN, explain, json } from '../api/client'
import { campusDate, useResource } from '../api/data'
import ledgerArt from '../../../static/ledger-spot.webp'
import trainingArt from '../../../static/training-spot.webp'

interface Transaction {
  note?: string
  id: string
  date: string
  item: string
  amount: number
  category: string
  kind: string
}
interface Reminder {
  uid: string
  title: string
  category: string
  when: string | null
  source: string
  check_note?: string
}
interface Health {
  today_steps: number | null
  water_cups: number
  sleep_hours: number | null
  mood: string | null
  week_minutes: number
  history: {
    date: string
    steps: number | null
    sleep: number | null
    water: number | null
    mood: string | null
  }[]
  workouts: {
    id: string
    date: string
    sport: string
    minutes: number
    distance_km?: number
    note?: string
  }[]
  step_goal: number
  exercise_goal: number
  exercise_minutes_goal: number | null
  fitness_plan?: {
    training?: { start: string; sport: string; minutes: number }[]
    meals?: { meal: string; kcal: number }[]
  }
}
export interface LifeData {
  finance: {
    spent: number
    income: number
    remaining: number | null
    monthly_budget: number | null
    suggested_daily: number | null
    categories: Record<string, number>
    category_budgets: Record<string, number>
    recent_transactions: Transaction[]
  }
  health: Health
  sports: string[]
  todos: { id: number | string; task: string; deadline: string; done: boolean }[]
  travel: {
    trip_name: string
    date: string
    packing_list: string[]
    itinerary: { time: string; activity: string; location: string; cost: number }[]
  } | null
  packing_checked: string[]
  reminders: Reminder[]
  catalog: Reminder[]
}
export const val = (f: FormData, k: string) => String(f.get(k) ?? '').trim()
export const num = (f: FormData, k: string) => (val(f, k) === '' ? undefined : Number(val(f, k)))
export type Change = Record<string, unknown>
export function useLifeSave(refresh: () => void) {
  const last = useRef<{ body: string; id: string }>()
  return async (change: Change) => {
    const body = JSON.stringify(change)
    if (last.current?.body !== body) last.current = { body, id: crypto.randomUUID() }
    await api('/life', json('POST', { id: last.current.id, change }))
    last.current = undefined
    refresh()
  }
}

export function ActionForm({
  children,
  button,
  submit,
  clear = false,
}: {
  children?: ReactNode
  button: string
  submit: (data: FormData) => Promise<unknown>
  clear?: boolean
}) {
  const [pending, setPending] = useState(false),
    [error, setError] = useState('')
  return (
    <form
      className="native-form"
      onSubmit={async (e) => {
        e.preventDefault()
        if (pending) return
        const form = e.currentTarget
        setPending(true)
        setError('')
        try {
          await submit(new FormData(form))
          if (clear) form.reset()
        } catch (e) {
          setError(explain(e))
        } finally {
          setPending(false)
        }
      }}
    >
      {children}
      {error && <p role="alert">{error}</p>}
      <button className="secondary" disabled={pending}>
        {pending ? '处理中…' : button}
      </button>
    </form>
  )
}
export function Input({
  label,
  name,
  type = 'text',
  required = false,
  value,
  min,
  max,
  step,
}: {
  label: string
  name: string
  type?: string
  required?: boolean
  value?: string | number
  min?: string | number
  max?: string | number
  step?: number | string
}) {
  return (
    <label>
      {label}
      <input
        name={name}
        type={type}
        required={required}
        defaultValue={value}
        min={min}
        max={max}
        step={step}
      />
    </label>
  )
}
export function Switches<T extends string>({
  options,
  selected,
  select,
  label,
}: {
  options: readonly T[]
  selected: T
  select: (v: T) => void
  label: string
}) {
  return (
    <nav className="tool-switches" aria-label={label}>
      {options.map((o) => (
        <button key={o} aria-pressed={selected === o} onClick={() => select(o)}>
          {o}
        </button>
      ))}
    </nav>
  )
}
const groups = ['收支与预算', '健康与训练', '待办与旅行', '机会日历'] as const
type LifeGroup = (typeof groups)[number]
function LifeCover({ group, data, month }: { group: LifeGroup; data?: LifeData; month: string }) {
  const today = campusDate()
  const ledger = group === '收支与预算', training = group === '健康与训练'
  let caption = ''
  let fraction: number | undefined
  if (ledger) {
    caption = month.replace('-', ' 年 ') + ' 月账本'
    const budget = data?.finance.monthly_budget
    if (budget && budget > 0 && data) {
      fraction = data.finance.spent / budget
      caption += ' · 预算已用 ' + Math.round(fraction * 100) + '%'
    }
  } else if (training && data) {
    const { week_minutes, exercise_minutes_goal } = data.health
    caption = '本周训练 ' + week_minutes + ' 分钟'
    if (exercise_minutes_goal && exercise_minutes_goal > 0) {
      fraction = week_minutes / exercise_minutes_goal
      caption += ' / 目标 ' + exercise_minutes_goal + ' 分钟'
    }
  } else if (group === '待办与旅行' && data) {
    caption = '待完成 ' + data.todos.filter(t => !t.done).length + ' 项'
    if (data.travel?.trip_name) caption += ' · ' + data.travel.trip_name
  } else if (group === '机会日历' && data) {
    caption = '今天 ' + Number(today.slice(5, 7)) + ' 月 ' + Number(today.slice(8)) + ' 日 · 已关注 ' + data.reminders.length + ' 项'
  }
  return <header className="life-cover">
    <div><h2>生活记录</h2><p>{caption}</p></div>
    <div className="life-spot" aria-hidden="true">
      <i className="life-ring" style={fraction === undefined ? undefined : {
        background: 'conic-gradient(var(--sage) ' + Math.min(100, Math.max(0, fraction * 100)) + '%, var(--rule) 0)'
      }} />
      {ledger || training ? <img alt="" width="88" height="88" src={ledger ? ledgerArt : trainingArt} />
        : group === '待办与旅行' ? <span className="life-compass"><i /></span>
        : <span className="life-date"><small>{Number(today.slice(5, 7))} 月</small>{Number(today.slice(8))}</span>}
    </div>
  </header>
}
export function Life({ revision, refresh }: { revision: number; refresh: () => void }) {
  const [group, setGroup] = useState<(typeof groups)[number]>('收支与预算')
  const [month, setMonth] = useState(campusDate().slice(0, 7))
  const { data, error } = useResource<LifeData>('/life?month=' + month + '-01', revision)
  const save = useLifeSave(refresh)
  return (
    <section className="sheet native-work">
      <LifeCover group={group} data={data} month={month} />
      <Switches options={groups} selected={group} select={setGroup} label="生活记录入口" />
      {error && (
        <p role="alert">
          {error} <button onClick={refresh}>重试</button>
        </p>
      )}
      {data && (
        <>
          {group === '收支与预算' && (
            <Ledger data={data} month={month} setMonth={setMonth} save={save} refresh={refresh} />
          )}
          {group === '健康与训练' && <HealthLog data={data} save={save} />}
          {group === '待办与旅行' && <Plans data={data} save={save} />}
          {group === '机会日历' && <Opportunities data={data} save={save} refresh={refresh} />}
        </>
      )}
    </section>
  )
}
type LifeProps = { data: LifeData; save: (change: Change) => Promise<void> }
function Ledger({
  data,
  month,
  setMonth,
  save,
  refresh,
}: LifeProps & { month: string; setMonth: (m: string) => void; refresh: () => void }) {
  const f = data.finance
  const [cash, setCash] = useState('')
  return (
    <>
      <label className="inline-label">
        账本月份
        <input
          type="month"
          value={month}
          onChange={(e) => {
            if (e.target.value) setMonth(e.target.value)
          }}
        />
      </label>
      <ul className="life-readings" aria-label="月度收支">
        <li><i aria-hidden="true">↙</i>收入 ¥{f.income}</li>
        <li><i aria-hidden="true">↗</i>支出 ¥{f.spent}</li>
        <li><i aria-hidden="true">◎</i>{f.remaining == null ? '尚未设总预算' : '预算剩余 ¥' + f.remaining}</li>
      </ul>
      <ActionForm
        clear
        button="保存流水"
        submit={(d) =>
          save({
            kind: 'money',
            title: val(d, 'title'),
            amount: num(d, 'amount'),
            category: val(d, 'category'),
            day: val(d, 'day'),
            direction: val(d, 'direction'),
          })
        }
      >
        <div className="fields">
          <Input label="收支项目" name="title" required />
          <Input label="金额（元）" name="amount" type="number" min=".01" step=".01" required />
          <label>
            类型
            <select name="direction">
              <option>支出</option>
              <option>收入</option>
            </select>
          </label>
          <Input label="分类" name="category" required value="餐饮" />
          <Input
            label="发生日期"
            name="day"
            type="date"
            required
            value={campusDate()}
            max={campusDate()}
          />
        </div>
      </ActionForm>
      <details>
        <summary>设置预算</summary>
        <ActionForm
          button="保存月预算"
          submit={(d) =>
            save({
              kind: 'budget',
              amount: num(d, 'amount'),
              month: month + '-01',
              category: val(d, 'category') || null,
            })
          }
        >
          <div className="fields">
            <Input label="预算（元）" name="amount" type="number" min="0" step=".01" required />
            <Input label="预算分类（留空为总预算）" name="category" />
          </div>
        </ActionForm>
        {Object.entries(f.category_budgets).map(([k, v]) => (
          <p key={k}>
            {k} · ¥{f.categories[k] || 0} / ¥{v}
          </p>
        ))}
      </details>
      <details>
        <summary>生活费能花到月底吗</summary>
        <ActionForm
          button="试算每日可用金额"
          submit={async (d) => {
            const flows = (key: string) =>
              val(d, key)
                .split('\n')
                .filter((x) => x.trim())
                .map((s) => {
                  const [date, amount] = s.trim().split(/\s+/)
                  return { date, amount: Number(amount) }
                })
            const r = await api<{
              baseline: { daily_cents: number }
              with_income: { daily_cents: number }
            }>(
              '/life/cash-plan',
              json('POST', {
                balance: num(d, 'balance'),
                bills: flows('bills'),
                income: flows('income'),
              }),
            )
            setCash(
              '按已知账单每天可用 ¥' +
                r.baseline.daily_cents / 100 +
                '；计入预计收入后 ¥' +
                r.with_income.daily_cents / 100,
            )
          }}
        >
          <Input label="当前可支配余额" name="balance" type="number" min="0" step=".01" required />
          <label>
            本月待付账单（每行：日期 金额）
            <textarea name="bills" />
          </label>
          <label>
            本月预计收入（同上）
            <textarea name="income" />
          </label>
        </ActionForm>
        <p>{cash}</p>
      </details>
      <details>
        <summary>导入或导出流水</summary>
        <a href={API_ORIGIN + '/api/life/ledger.csv?month=' + month + '-01'}>导出本月 CSV</a>
        <LedgerImport refresh={refresh} />
      </details>
      <h3>本月流水</h3>
      {f.recent_transactions.length === 0 ? (
        <p className="empty">这个月还没有流水。</p>
      ) : (
        <ul className="record-list">
          {f.recent_transactions.map((t) => (
            <li key={t.id}>
              <span>
                {t.date} · {t.item} · {t.category}
              </span>
              <b>
                {t.kind === '收入' ? '+' : '−'}¥{t.amount}
              </b>
              <details>
                <summary>修改流水</summary>
                <ActionForm
                  button="保存修改"
                  submit={(d) =>
                    save({
                      kind: 'money',
                      record_id: t.id,
                      title: val(d, 'title'),
                      amount: num(d, 'amount'),
                      category: val(d, 'category'),
                      direction: t.kind,
                      day: t.date,
                      note: t.note || '',
                    })
                  }
                >
                  <Input label="修改项目名称" name="title" value={t.item} required />
                  <Input
                    label="修改金额"
                    name="amount"
                    type="number"
                    step=".01"
                    min=".01"
                    value={t.amount}
                    required
                  />
                  <Input label="修改分类" name="category" value={t.category} required />
                </ActionForm>
                <ActionForm
                  button="删除这笔流水"
                  submit={async () => {
                    if (window.confirm('删除这笔流水？'))
                      await save({ kind: 'remove', target: 'transaction', id: t.id })
                  }}
                />
              </details>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
export function LedgerImport({ refresh }: { refresh: () => void }) {
  const [note, setNote] = useState('')
  return <ActionForm button="导入 CSV" submit={async body => {
    const result = await api<{ added: number; skipped: number }>('/life/import-ledger', { method: 'POST', body })
    setNote(`已导入 ${result.added} 条，跳过 ${result.skipped} 条。`)
    refresh()
  }}>
    <label>流水 CSV<input type="file" accept=".csv" name="file" required /></label>
    {note && <p role="status">{note}</p>}
  </ActionForm>
}
function HealthLog({ data, save }: LifeProps) {
  const h = data.health
  return (
    <>
      <ul className="life-readings" aria-label="今日健康">
        <li><i className="water-drop" aria-hidden="true" />饮水 {h.water_cups} 杯</li>
        <li><i className="footsteps" aria-hidden="true" />步数 {h.today_steps ?? '—'}</li>
        <li><i aria-hidden="true">☾</i>睡眠 {h.sleep_hours ?? '—'} 小时</li>
        <li><i aria-hidden="true">☺</i>心情 {h.mood || '—'}</li>
      </ul>
      <ActionForm button="喝水 +1 杯" submit={() => save({ kind: 'water' })} />
      <ActionForm
        button="保存每日记录"
        clear
        submit={(d) =>
          save({
            kind: 'daily',
            day: val(d, 'day'),
            steps: num(d, 'steps'),
            sleep: num(d, 'sleep'),
            water: num(d, 'water'),
            mood: val(d, 'mood') || undefined,
          })
        }
      >
        <div className="fields">
          <Input
            label="记录日期"
            name="day"
            type="date"
            value={campusDate()}
            max={campusDate()}
            required
          />
          <Input label="步数" name="steps" type="number" min="0" />
          <Input label="睡眠小时" name="sleep" type="number" min="0" max="24" step=".1" />
          <Input label="饮水杯数" name="water" type="number" min="0" max="100" />
          <Input label="今天的心情" name="mood" />
        </div>
      </ActionForm>
      <h3>运动记录 · 本周 {h.week_minutes} 分钟</h3>
      <ActionForm
        button="记一次运动"
        clear
        submit={(d) =>
          save({
            kind: 'workout',
            sport: val(d, 'sport'),
            minutes: num(d, 'minutes'),
            day: val(d, 'day'),
            distance_km: num(d, 'distance'),
          })
        }
      >
        <div className="fields">
          <label>
            运动项目
            <select name="sport">
              {data.sports.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
          <Input label="运动时长（分钟）" name="minutes" type="number" required min="1" />
          <Input
            label="运动日期"
            name="day"
            type="date"
            value={campusDate()}
            max={campusDate()}
            required
          />
          <Input label="距离（公里，选填）" name="distance" type="number" min=".01" step=".01" />
        </div>
      </ActionForm>
      <details>
        <summary>最近七天与训练日志</summary>
        <ul className="record-list">
          {h.history.map((d) => (
            <li key={d.date}>
              {d.date} · {d.steps ?? '—'} 步 · {d.sleep ?? '—'} 小时 · {d.water ?? '—'} 杯 ·{' '}
              {d.mood || '—'}
            </li>
          ))}
          {h.workouts.map((w) => (
            <li key={w.id}>
              {w.date} · {w.sport} · {w.minutes} 分钟
              <details>
                <summary>修改训练</summary>
                <ActionForm
                  button="保存训练修改"
                  submit={(d) =>
                    save({
                      kind: 'workout',
                      record_id: w.id,
                      sport: val(d, 'sport'),
                      minutes: num(d, 'minutes'),
                      distance_km: num(d, 'distance'),
                      day: w.date,
                      note: w.note || '',
                    })
                  }
                >
                  <Input label="修改运动项目" name="sport" value={w.sport} required />
                  <Input
                    label="修改分钟数"
                    name="minutes"
                    type="number"
                    min="1"
                    value={w.minutes}
                    required
                  />
                  <Input
                    label="修改距离"
                    name="distance"
                    type="number"
                    step=".01"
                    min=".01"
                    value={w.distance_km}
                  />
                </ActionForm>
                <ActionForm
                  button="删除这次训练"
                  submit={async () => {
                    if (window.confirm('删除这次训练？'))
                      await save({ kind: 'remove', target: 'workout', id: w.id })
                  }}
                />
              </details>
            </li>
          ))}
        </ul>
      </details>
      <details>
        <summary>训练目标</summary>
        <ActionForm
          button="保存训练目标"
          submit={(d) =>
            save({
              kind: 'goals',
              steps: num(d, 'steps'),
              days: num(d, 'days'),
              minutes: num(d, 'minutes'),
            })
          }
        >
          <div className="fields">
            <Input
              label="每日目标步数"
              name="steps"
              type="number"
              required
              value={h.step_goal}
              min="100"
              max="200000"
            />
            <Input
              label="每周目标天数"
              name="days"
              type="number"
              required
              value={h.exercise_goal}
              min="1"
              max="7"
            />
            <Input
              label="每周目标分钟数"
              name="minutes"
              type="number"
              required
              value={h.exercise_minutes_goal ?? 0}
              min="0"
              max="1440"
            />
          </div>
        </ActionForm>
      </details>
      {h.fitness_plan?.training?.map((t) => (
        <p key={t.start}>
          {t.start} · {t.sport} {t.minutes} 分钟
        </p>
      ))}
      {h.fitness_plan?.meals?.map((m) => (
        <span key={m.meal}>
          {m.meal} {m.kcal} kcal　
        </span>
      ))}
    </>
  )
}
function Plans({ data, save }: LifeProps) {
  const trip = data.travel
  return (
    <>
      <h3>生活待办</h3>
      <ActionForm
        button="新增待办"
        clear
        submit={(d) => save({ kind: 'todo', title: val(d, 'title'), deadline: val(d, 'due') })}
      >
        <div className="fields">
          <Input label="待办内容" name="title" required />
          <Input label="截止日期" name="due" type="date" required value={campusDate()} />
        </div>
      </ActionForm>
      {data.todos.map((t) => (
        <ActionForm
          key={t.id}
          button={t.done ? '恢复待办' : '标记完成'}
          submit={() => save({ kind: 'tick', id: t.id, done: !t.done })}
        >
          <span>
            {t.done ? '✓ ' : ''}
            {t.task} · {t.deadline}
          </span>
        </ActionForm>
      ))}
      <h3>旅行与打包清单</h3>
      <ActionForm
        button="保存旅行"
        submit={(d) =>
          save({
            kind: 'trip',
            destination: val(d, 'place'),
            dates: val(d, 'dates'),
            packing_list: val(d, 'pack')
              .split(/[，,、\n]/)
              .map((x) => x.trim())
              .filter(Boolean),
          })
        }
      >
        <div className="fields">
          <Input label="目的地或旅行名称" name="place" value={trip?.trip_name} required />
          <Input label="出行日期" name="dates" value={trip?.date} required />
          <Input label="行李清单（用逗号分隔）" name="pack" value={trip?.packing_list?.join('，')} />
        </div>
      </ActionForm>
      {trip && (
        <>
          <ActionForm
            button="添加行程站点"
            clear
            submit={(d) =>
              save({
                kind: 'stop',
                time: val(d, 'time'),
                activity: val(d, 'activity'),
                location: val(d, 'location'),
                cost: num(d, 'cost') ?? 0,
              })
            }
          >
            <div className="fields">
              <Input label="行程时间" name="time" required />
              <Input label="活动" name="activity" required />
              <Input label="地点" name="location" required />
              <Input label="预计费用" name="cost" type="number" min="0" step=".01" />
            </div>
          </ActionForm>
          {trip.itinerary.map((s, i) => (
            <p key={i}>
              {s.time} · {s.activity} · {s.location} · ¥{s.cost}
            </p>
          ))}
          {trip.packing_list.map((item) => (
            <ActionForm
              key={item}
              button={data.packing_checked.includes(item) ? '取消已装' : '标记已装'}
              submit={() => save({ kind: 'pack', item, checked: !data.packing_checked.includes(item) })}
            >
              {item}
            </ActionForm>
          ))}
        </>
      )}
    </>
  )
}
function Opportunities({ data, save, refresh }: LifeProps & { refresh: () => void }) {
  const [topic, setTopic] = useState(''),
    [note, setNote] = useState('')
  return (
    <>
      <label>
        查找机会
        <input
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          placeholder="赛事、语言考试、会议或期刊"
        />
      </label>
      <ul className="record-list">
        {data.catalog
          .filter((r) => (r.title + r.category).includes(topic))
          .map((r) => (
            <li key={r.title}>
              <span>
                <a href={r.source} target="_blank" rel="noreferrer">
                  {r.title}
                </a>{' '}
                · {r.when || '日期待公布'}
              </span>
              <ActionForm
                button={data.reminders.some((x) => x.title === r.title) ? '已加入' : '加入日历'}
                submit={() =>
                  save({
                    kind: 'reminder',
                    title: r.title,
                    category: r.category,
                    source: r.source,
                    when: r.when,
                  })
                }
              />
            </li>
          ))}
      </ul>
      <details>
        <summary>添加自己的机会提醒</summary>
        <ActionForm
          button="保存提醒"
          clear
          submit={(d) =>
            save({
              kind: 'reminder',
              title: val(d, 'title'),
              category: val(d, 'category'),
              when: val(d, 'when') || null,
              source: val(d, 'source'),
            })
          }
        >
          <div className="fields">
            <Input label="事项名称" name="title" required />
            <label>
              机会类别
              <select name="category">
                {['赛事', '语言考试', '学术会议', '期刊征稿', '校内通知'].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
            <Input label="日期（待公布可留空）" name="when" type="date" />
            <Input label="公开来源" name="source" type="url" />
          </div>
        </ActionForm>
      </details>
      <h3>我的机会日历</h3>
      <a href={API_ORIGIN + '/api/life/calendar.ics'}>导出日历 ICS</a>
      {data.reminders.map((r) => (
        <div key={r.uid}>
          <p>
            {r.title} · {r.when || '关注中'}　{r.check_note}
          </p>
          {r.source && (
            <ActionForm
              button="通过 Tavily 复查公开原文"
              submit={async () => {
                const res = await api<{ note: string; text: string }>(
                  '/life/recheck',
                  json('POST', { uid: r.uid }),
                )
                setNote(res.note + ' ' + res.text)
                refresh()
              }}
            />
          )}
        </div>
      ))}
      {note && <blockquote>{note}</blockquote>}
    </>
  )
}
