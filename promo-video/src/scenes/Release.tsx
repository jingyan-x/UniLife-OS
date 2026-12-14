import { AbsoluteFill } from 'remotion'
import { Popup, Ring } from '../components/Visuals'
import { ease, useShotFrame } from '../motion'

export function Release() {
  const frame = useShotFrame('release')
  return <AbsoluteFill className="dark-stage">
    <div className="closing-orbits" style={{ transform: `translate(-50%, -50%) scale(${.78+.25*ease(frame,0,120)})` }} />
    <div className="closing-card">
      <Popup frame={frame}>
        <Ring size={104} />
        <h2>UniLife-OS</h2>
        <p>github.com/jingyan-x/UniLife-OS</p>
        <span>Windows <i /> macOS <i /> Linux</span>
      </Popup>
    </div>
  </AbsoluteFill>
}
