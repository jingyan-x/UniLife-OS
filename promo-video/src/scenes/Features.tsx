import { AbsoluteFill } from 'remotion'
import { Popup, Screenshot, StageHeader } from '../components/Visuals'
import { ease, mix, useShotFrame } from '../motion'

export function WhatIf() {
  const frame = useShotFrame('whatif')
  const choice = ease(frame, 58, 106)
  return <AbsoluteFill className="paper-stage" data-shot="whatif">
    <StageHeader chapter="WHAT-IF · 负载推演" />
    <div className="feature-heading"><Popup frame={frame} from={5}><h2>再加一门课，会怎样？</h2></Popup></div>
    <div className="feature-panels">
      <Popup frame={frame} from={27} className="whatif-input">
        <small>假设新增一门课</small>
        <h3>每周多投入 {Math.round(5 * choice)} 小时</h3>
        <div><span style={{ width: mix(9, 71, choice) + '%' }} /></div>
        <p>上课 2 小时 · 课外 3 小时</p>
      </Popup>
      <Popup frame={frame} from={108} className="whatif-output">
        <div className="whatif-image">
          <Screenshot file="energy-whatif.png" alt="试算结果，自习时间减少五小时，高负荷天数增加四天" width={1560}
            fallback={<div className="feature-fallback"><strong>自习余量 85.5 → 80.5 小时</strong><p>高负荷 0 → 4 天 · 休息余量 56 小时</p></div>} />
        </div>
        <small>基于真实课表和个人精力预算 · 试算不改原日程</small>
      </Popup>
    </div>
  </AbsoluteFill>
}

export function Forms() {
  const frame = useShotFrame('forms')
  const filling = frame < 150
  const phaseFrame = filling ? frame : frame - 150
  return <AbsoluteFill className="paper-stage" data-shot="forms">
    <StageHeader chapter="FILES · 材料工作台" />
    <div className="feature-heading">
      <Popup key={String(filling)} frame={phaseFrame} from={4}>
        <h2>{filling ? '手里的证明，能直接填表。' : '交之前，再检查一遍。'}</h2>
      </Popup>
    </div>
    {filling ? <div className="form-workflow">
      <Popup frame={frame} from={18} className="soft-window form-library">
        <div className="window-cap">数字资产库</div>
        <div className="forms-library-image">
          <Screenshot file="assets-form-fill.png" alt="保存在资产库内的示例志愿证明" width={1950} left={-23} top={-40}
            fallback={<div className="feature-fallback"><strong>志愿证明</strong><p>姓名 · Ada</p></div>} />
        </div>
        <p>从已有证明提取字段，填入 Word 或 Excel 模板。</p>
      </Popup>
      <Popup frame={frame} from={40} className="soft-window form-mapping">
        <div className="window-cap">先核对 · 再导出</div>
        <div className="forms-mapping-image">
          <Screenshot file="assets-form-fill.png" alt="字段映射、附件命名与 ZIP 导出的真实审批" width={2140} left={-1435} top={-22}
            fallback={<div className="feature-fallback"><strong>确认字段映射、附件名称与 ZIP 导出</strong><p>姓名、证明原件、合并材料 PDF</p></div>} />
        </div>
      </Popup>
    </div> : <Popup key="check" frame={phaseFrame} from={12} className="submit-report soft-window">
      <div className="window-cap">提交前检查<small>示例 · 3 页实验报告</small></div>
      <div className="submission-image">
        <Screenshot file="promo-submission.png" alt="本地检查报告提示超页、姓名与学号可能泄露" width={1552} left={10} top={18}
          fallback={<div className="feature-fallback"><strong>需修改 · PDF 超出 2 页上限</strong><p>需核对 · 正文可能包含姓名与学号</p></div>} />
      </div>
    </Popup>}
  </AbsoluteFill>
}

export function Campus() {
  const frame = useShotFrame('campus')
  return <AbsoluteFill className="paper-stage" data-shot="campus">
    <StageHeader chapter="DAILY CAMPUS · 日常协同" />
    <div className="feature-heading"><Popup frame={frame} from={5}><h2>组会约得上，下堂课赶得上。</h2></Popup></div>
    <div className="campus-results">
      <Popup frame={frame} from={25} className="campus-panel soft-window">
        <div className="window-cap">我们什么时候都空</div>
        <p>发邀约码，收回填码。取重合的时段。</p>
        <div className="meeting-image">
          <Screenshot file="promo-meeting.png" alt="两组候选时段的真实回填汇总，第二个时段四人可来" width={803} top={11}
            fallback={<div className="feature-fallback"><strong>16:00 · 4 人可来</strong></div>} />
        </div>
        <div className="campus-takeaway">16:00 · 四人都能来</div>
      </Popup>
      <Popup frame={frame} from={83} className="campus-panel soft-window">
        <div className="window-cap">我现在赶得上吗</div>
        <p>算上校区面积、步速和缓冲时间。</p>
        <div className="arrival-image">
          <Screenshot file="promo-arrival.png" alt="提交出发时间后得到预计步行时长和最晚出发时间" width={912} top={6}
            fallback={<div className="feature-fallback"><strong>按估算赶得上</strong><p>给出预计步行区间和最晚出发时间</p></div>} />
        </div>
        <div className="campus-takeaway">12:26 · 最晚出发</div>
      </Popup>
    </div>
    <Popup frame={frame} from={143} className="daily-line">同一个聊天入口还能记账、记运动、跟踪机会提醒。</Popup>
  </AbsoluteFill>
}
