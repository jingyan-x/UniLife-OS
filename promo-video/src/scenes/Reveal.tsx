import { AbsoluteFill } from 'remotion'
import { Popup, Ring, Screenshot } from '../components/Visuals'
import { ease, mix, pop, useShotFrame } from '../motion'

export function Reveal() {
  const frame = useShotFrame('reveal')
  const camera = ease(frame, 43, 105)
  const arrived = pop(frame, 73)
  const drift = ease(frame, 108, 201)
  return <AbsoluteFill className="paper-stage">
    <div className="reveal-orbit" />
    <div className="reveal-copy" style={{ left: mix(960, 450, camera), transform: 'translateX(-50%)' }}>
      <Popup frame={frame} from={5}>
        <Ring size={78} />
        <h1>UniLife-OS</h1>
        <p>聊一句，办成一件事。</p>
      </Popup>
    </div>
    <div className="reveal-device" style={{
      opacity: ease(frame, 72, 105),
      transform: `perspective(1700px) translate(${mix(175, 0, arrived)}px, ${mix(110, 0, arrived)}px) rotateY(${mix(-24, -5, arrived)}deg) rotateX(${mix(10, 2, arrived)}deg) scale(${mix(.89, 1.025, drift)})`,
    }}>
      <div className="device-bar"><span /><span /><span /></div>
      <div className="reveal-screen">
        <Screenshot file="hero-workbench.png" alt="真实工作台与右侧助手" width={990} left={-8} top={-5 - 27 * drift}
          fallback={<div className="reveal-fallback"><h2>校园工作台</h2><div><strong>精力日程</strong><p>本周课表与待办</p></div><aside><strong>校园助手</strong><p>我周三晚上要训练</p></aside></div>} />
      </div>
    </div>
  </AbsoluteFill>
}
