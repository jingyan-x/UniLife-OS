import { ReleaseCode } from '../components/ReleaseCode'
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
  const fade = ease(frame, 99, 119)
  const closing = ease(frame, 116, 142)
  const bridge = ease(frame, 98, 111) * (1 - ease(frame, 117, 132))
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
        {installers.map(([name, detail], i) => <Popup key={name} frame={frame} from={i * 6 + 32} className="spec-tile">
          <strong>{name}</strong><span>{detail}</span>
        </Popup>)}
      </div>
    </div>}
    {bridge > 0 && <div style={{
      position: 'absolute', left: 960, top: 480, opacity: bridge,
      transform: `translate(-50%,-50%) rotate(${frame*2}deg) scale(${.55+bridge*.45})`,
    }}><Ring size={150} /></div>}
    {closing > 0 && <div className="closing-card" style={{ opacity: closing }}>
      <Popup frame={frame} from={116}>
        <Ring size={100} />
        <h2>UniLife-OS</h2>
        <p>github.com/jingyan-x/UniLife-OS</p>
        <span>下载桌面版 <i /> GitHub Releases · v0.1.0</span>
      </Popup>
      <div className="scan"><ReleaseCode /><strong>扫码下载桌面版</strong></div>
    </div>}
  </AbsoluteFill>
}
