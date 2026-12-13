import { AbsoluteFill } from 'remotion'
import { Popup, Ring, StageHeader } from '../components/Visuals'
import { ease, mix, useShotFrame } from '../motion'

const stack = [
  ['Pydantic AI', '工具与审批'],
  ['FastAPI', '本机 API'],
  ['Tauri 2.0', '桌面与 Sidecar'],
]
const installers = [
  ['Windows', 'x64 · EXE'],
  ['macOS', 'Apple Silicon · DMG'],
  ['Linux', 'x86-64 · AppImage / DEB'],
]

export function Release() {
  const frame = useShotFrame('release')
  const fade = ease(frame, 106, 137)
  const closing = ease(frame, 139, 166)
  return <AbsoluteFill className="dark-stage release-stage">
    <StageHeader chapter="DESKTOP · v0.1.0" dark />
    <div className="closing-orbits" style={{ transform: `translate(-50%, -50%) scale(${mix(.89, 1.08, ease(frame, 0, 240))})` }} />
    {fade < 1 && <div className="release-spec" style={{ opacity: 1 - fade, transform: `translateY(${fade * -32}px)` }}>
      <div className="grid grid-cols-3 gap-5">
        {stack.map(([name, detail], i) => <Popup key={name} frame={frame} from={i * 8 + 5} className="spec-tile">
          <strong>{name}</strong><span>{detail}</span>
        </Popup>)}
      </div>
      <div className="grid grid-cols-3 gap-5">
        {installers.map(([name, detail], i) => <Popup key={name} frame={frame} from={i * 8 + 53} className="spec-tile">
          <strong>{name}</strong><span>{detail}</span>
        </Popup>)}
      </div>
    </div>}
    {closing > 0 && <div className="closing-card" style={{ opacity: closing }}>
      <Popup frame={frame} from={139}>
        <Ring size={100} />
        <h2>UniLife-OS</h2>
        <p>github.com/jingyan-x/UniLife-OS</p>
        <span>下载桌面版 <i /> GitHub Releases · v0.1.0</span>
      </Popup>
    </div>}
  </AbsoluteFill>
}
