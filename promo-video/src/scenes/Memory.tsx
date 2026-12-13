import { AbsoluteFill } from 'remotion'
import { Cursor, Popup, Ring, Screenshot, StageHeader } from '../components/Visuals'
import { ease, mix, useShotFrame } from '../motion'

const message = '我周三晚上要训练'

export function Memory() {
  const frame = useShotFrame('memory')
  const typed = message.slice(0, Math.min(message.length, Math.floor(Math.max(0, frame - 32) / 6)))
  const sent = ease(frame, 87, 101)
  const memorized = ease(frame, 200, 215)
  const beam = ease(frame, 200, 231)
  const pulse = ease(frame, 224, 237) * (1 - ease(frame, 262, 315))
  const push = ease(frame, 206, 328)
  const draft = frame < 93
  return <AbsoluteFill className="paper-stage">
    <StageHeader chapter="CHAT · 记忆联动" />
    <div className="feature-heading">
      <Popup frame={frame} from={5}><h2>周三晚，留给训练。</h2></Popup>
    </div>
    <div className="memory-layout" style={{
      transform: `translate(${mix(0, 15, push)}px, ${mix(0, -4, push)}px) scale(${mix(1, 1.022, push)})`,
      transformOrigin: '40% 60%',
    }}>
      <div className="calendar-window soft-window">
        <div className="window-cap"><span>精力日程</span><small>本周 · 北京时间</small></div>
        <div className="calendar-crop">
          <Screenshot file="chat-memory-sync.png" alt="真实课表中的周三训练块" width={1715} height={659} left={-26} top={-23}
            fallback={<div className="calendar-fallback">
              {['周一', '周二', '周三', '周四', '周五', '周六', '周日'].map(day => <div key={day}>{day}</div>)}
              <strong>训练<br /><small>18:00–21:00</small></strong>
            </div>} />
          <div className="calendar-mask" style={{ opacity: 1 - ease(frame, 226, 242) }} />
          <div className="calendar-highlight" style={{ opacity: pulse }} />
          <div className="calendar-lock" style={{ opacity: ease(frame, 231, 250) }}>✓ 已预留 · 周三 18:00–21:00</div>
        </div>
      </div>
      <div className="chat-window soft-window">
        <div className="window-cap"><Ring size={22} /> 校园助手</div>
        <div className="chat-conversation">
          <div className="chat-bubble" style={{ opacity: sent }}>{message}</div>
          <div className="chat-reply" style={{ opacity: ease(frame, 107, 125) }}>要不要把这段时间留在每周日程？</div>
          <Popup frame={frame} from={126} className="remember-card">
            <small>{memorized > .6 ? '✓ 已记住' : '已识别排程偏好'}</small>
            <strong>周三晚上训练</strong>
            <p>每周三 · 18:00–21:00</p>
            <div className="remember-actions" style={{ opacity: 1 - memorized }}>
              <b>确认记住</b><span>忽略</span>
            </div>
          </Popup>
        </div>
        <div className="chat-compose">
          <span>{draft ? typed : '接着聊，或问问这周的安排…'}</span>
          {frame > 24 && draft && <i style={{ opacity: frame % 24 < 14 ? 1 : 0 }} />}
          <b>↑</b>
        </div>
      </div>
    </div>
    <div className="memory-beam" aria-hidden style={{
      left: mix(1390, 556, beam), top: mix(671, 668, beam) - 124 * Math.sin(beam * Math.PI),
      opacity: ease(frame, 198, 205) * (1 - ease(frame, 225, 243)),
    }} />
    {frame < 226 && <Cursor frame={frame} points={[[135, 1605, 758], [193, 1382, 672], [207, 1382, 672], [226, 1570, 755]]} click={199} />}
  </AbsoluteFill>
}
