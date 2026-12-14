import { AbsoluteFill } from 'remotion'
import { Cursor, Popup, Screenshot, StageHeader } from '../components/Visuals'
import { ease, mix, useShotFrame } from '../motion'

export function Sync() {
  const frame = useShotFrame('sync')
  const focus = ease(frame, 15, 60)
  const progress = ease(frame, 104, 154)
  const complete = ease(frame, 153, 169)
  const resting = frame >= 173
  return <AbsoluteFill className="paper-stage">
    <StageHeader chapter="SUAT 教务同步　 /　 本机 SQLite" />
    <div className="chapter-copy">
      <Popup frame={frame} from={8}>
        <h2>课表更新，<br />日程跟着变。</h2>
        <p>通过浏览器扩展导入深理工教务记录。</p>
      </Popup>
      <Popup frame={frame} from={174} className="scope-note">
        <span className="check-dot">✓</span> 教务登录态留在浏览器
      </Popup>
    </div>
    <div className="sync-device soft-window">
      <div className="window-cap">从本人教务导入</div>
      <div className="sync-image">
        <div className="absolute inset-0" style={{
          opacity: 1 - ease(frame, 90, 100),
          transform: `translateX(${mix(10, 0, focus)}px)`,
        }}>
          <Screenshot file="onboarding-suat.png" alt="教务导入和浏览器扩展向导" width={1870} left={-911} top={-23}
            fallback={<div className="sync-fallback"><h3>从本人教务导入</h3><p>☑ 课表　☑ 考试安排　☑ 各学期成绩</p><p>导入教务信息</p><hr /><p>安装或检查扩展 · 3 步</p></div>} />
          <div className="sync-action" style={{ opacity: ease(frame, 24, 49) }} />
        </div>
        <div className="sync-progress" style={{ opacity: ease(frame, 98, 106) }}>
          <small>{complete > .8 ? '✓ 同步完成' : '核对所选教务记录'}</small>
          {resting ? <p>课表、考试安排和成绩摘录已写入本机。</p> : <div><i style={{ width: 100 * progress + '%' }} /></div>}
        </div>
      </div>
    </div>
    <div className="local-badge" style={{ opacity: ease(frame, 154, 173) }}><b>●</b> Local-first · 本机存储</div>
    <div className="sync-results">
      {[
        { at: 141, title: '课表', line: '离散数学 · 周一 08:30' },
        { at: 158, title: '考试', line: '考场与开考时间' },
        { at: 178, title: '成绩摘录', line: '按学期保存在本机' },
      ].map(card => <Popup key={card.title} frame={frame} from={card.at} className="sync-result">
        <span className="check-dot">✓</span><strong>{card.title}</strong><p>{card.line}</p>
      </Popup>)}
    </div>
    {frame < 115 && <Cursor frame={frame} points={[[33, 1580, 662], [78, 966, 389], [100, 966, 389], [128, 1215, 524]]} click={82} />}
  </AbsoluteFill>
}
