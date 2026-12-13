import { AbsoluteFill } from 'remotion'
import { StageHeader } from '../components/Visuals'
import { ease, pop, mix, useShotFrame } from '../motion'

const items = [
  { x: 102, y: 170, w: 455, h: 190, angle: -8, at: 7, kind: 'chat' },
  { x: 1152, y: 182, w: 620, h: 313, angle: 7, at: 22, kind: 'sheet' },
  { x: 212, y: 615, w: 590, h: 245, angle: -6, at: 44, kind: 'sheet' },
  { x: 1394, y: 613, w: 400, h: 164, angle: 9, at: 56, kind: 'deadline' },
  { x: 721, y: 160, w: 429, h: 158, angle: -4, at: 31, kind: 'deadline' },
  { x: 113, y: 420, w: 306, h: 150, angle: 4, at: 41, kind: 'chat' },
  { x: 881, y: 729, w: 416, h: 145, angle: -5, at: 62, kind: 'chat' },
] as const

export function Chaos() {
  const frame = useShotFrame('chaos')
  const collapse = ease(frame, 137, 164)
  const title = ease(frame, 46, 75)
  return <AbsoluteFill className="dark-stage chaos-stage">
    <StageHeader chapter="CAMPUS OVERLOAD" dark />
    <div className="chaos-grid" />
    {items.map((card, index) => {
      const p = pop(frame, card.at)
      const x = mix(card.x, 960 - card.w / 2, collapse)
      const y = mix(card.y, 522 - card.h / 2, collapse)
      return <article key={card.x} className={`chaos-card ${card.kind}`} style={{
        left: x, top: y, width: card.w, height: card.h,
        opacity: ease(frame, card.at, card.at + 8) * (1 - collapse),
        transform: `translateY(${(1 - p) * 70}px) rotate(${card.angle * (1 - collapse)}deg) scale(${mix(.84, 1, p) * (1 - .88 * collapse)})`,
      }}>
        {card.kind === 'chat' && <>
          <div className="flex items-center justify-between"><small>课程群 · 新消息</small><i>{[38, 7, 24][index % 3]}</i></div>
          <strong>{['下周实验地点调整', '老师刚补了提交要求', '这个附件是最新版吗？'][index % 3]}</strong>
        </>}
        {card.kind === 'sheet' && <>
          <small>课程表 · 本学期</small><div className="chaos-table">
            {Array.from({ length: 24 }, (_, j) => <span key={j}>{['第 4 周', 'A-204', '待确认', '13:30', '课程', '补课'][(j + index) % 6]}</span>)}
          </div>
        </>}
        {card.kind === 'deadline' && <><small>DDL · 今天</small><strong>{index === 3 ? '23:59 截止' : '材料还没签字'}</strong><div className="red-rule" /></>}
      </article>
    })}
    <div className="chaos-center" style={{ opacity: title * (1 - ease(frame, 134, 150)), transform: `scale(${mix(1, .1, collapse)})` }}>
      <p>消息越多，</p><p>越难知道先做什么。</p>
    </div>
    <div className="collapse-ring" style={{
      opacity: ease(frame, 150, 159) * (1 - ease(frame, 160, 178)),
      transform: `translate(-50%, -50%) scale(${mix(.15, 1.9, ease(frame, 153, 177))})`,
    }} />
  </AbsoluteFill>
}
