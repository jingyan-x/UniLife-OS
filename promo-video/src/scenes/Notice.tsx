import { AbsoluteFill } from 'remotion'
import { Cursor, Popup, Screenshot, StageHeader } from '../components/Visuals'
import { ease, mix, useShotFrame } from '../motion'

export function Notice() {
  const frame = useShotFrame('notice')
  const dropped = ease(frame, 21, 83)
  const screened = ease(frame, 93, 130)
  const approved = ease(frame, 245, 255)
  return <AbsoluteFill className="paper-stage notice-stage">
    <StageHeader chapter="通知解析　 /　 前置任务倒推" />
    <div className="feature-heading">
      <Popup frame={frame} from={0}><h2>先盖章，再提交。</h2></Popup>
    </div>
    <div className="notice-inbox">
      <small>群聊通知</small>
      <div className="drop-slot" style={{ borderColor: dropped > .9 ? '#628469' : undefined }}>
        <span style={{ opacity: 1 - ease(frame, 25, 61) }}>把群通知拖到这里</span>
      </div>
    </div>
    <div className="notice-source" style={{
      opacity: ease(frame, 7, 23), transform: `translate(${mix(-32, 0, dropped)}px, ${mix(204, 0, dropped)}px)`,
    }}>
      <small>学院通知群</small>
      <p style={{ color: screened > .62 ? '#777367' : undefined, textDecoration: screened > .62 ? 'line-through' : undefined }}>收到请回复，群文件里还有往届照片。</p>
      <p><mark style={{ backgroundColor: screened > .7 ? '#e6eddc' : 'transparent' }}>12 月 23 日 16:00 截止，报名表需学院盖章。</mark></p>
    </div>
    <Popup frame={frame} from={128} className="notice-chain">
      <div><b>12.21</b><span>提前 2 天到学院盖章</span><small>建议办理</small></div>
      <div><b>12.23</b><span>提交报名表 · 16:00</span><small>原文截止</small></div>
    </Popup>
    <div className="notice-review">
      {frame < 148 && <div className="deadline-preview" style={{opacity:ease(frame,8,32)*(1-ease(frame,134,147))}}>
        <span>原文截止日期</span>
        <strong>12.23</strong>
        <p style={{opacity:ease(frame,78,107)}}>往前留出两天　→　12.21 去盖章</p>
      </div>}
      <Popup frame={frame} from={147} className="notice-review-body soft-window">
        <div className="window-cap">HITL · 写入前由你确认</div>
        {approved < .58 ? <div className="notice-real">
          <Screenshot file="notice-hitl.png" alt="确认写入盖章待办和正式截止" width={2220} top={-8} left={-1496}
            fallback={<div className="reference-fallback"><strong>确认写入通知和前置待办</strong><p>12.21 · 学院盖章</p><p>12.23 · 提交报名表</p><b className="notice-submit">确认执行</b></div>} />
        </div> : <div className="notice-confirm">
          <small>✓ 已保存至本机</small>
          <h3>两项安排已写入</h3>
          <p>学院盖章成为正式提交的前置事项。</p>
        </div>}
      </Popup>
    </div>
    {frame < 104
      ? <Cursor frame={frame} points={[[13, 340, 604], [25, 340, 604], [83, 463, 427], [103, 510, 439]]} click={28} />
      : frame < 255 && <Cursor frame={frame} points={[[183, 1650, 757], [238, 1216, 708], [250, 1216, 708], [255, 1465, 750]]} click={245} />}
  </AbsoluteFill>
}
