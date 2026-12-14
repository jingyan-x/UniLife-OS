import { AbsoluteFill } from 'remotion'
import { Cursor, Popup, StageHeader } from '../components/Visuals'
import { ease, mix, useShotFrame } from '../motion'

export function WhatIf() {
  const f = useShotFrame('whatif')
  const p = ease(f, 54, 122)
  const days = Math.round(p * 4)
  const hours = Math.round(50*p)/10
  return <AbsoluteFill className="dark-stage capacity" data-shot="whatif">
    <StageHeader chapter="What-if 推演　 /　 Python 按精力预算计算" dark />
    <div className="feature-heading"><Popup frame={f}><h2>再选一门课，还能自习多久？</h2></Popup></div>
    <div className="scenario">
      <Popup frame={f} from={7} className="slider-panel">
        <small>每周新增投入</small>
        <h3>+{hours.toFixed(1)} <span>小时</span></h3>
        <div className="track"><div style={{width: 70*p+'%'}} /></div>
        <p style={{opacity:ease(f,93,122)}}>上课 2 小时　＋　课外 3 小时</p>
      </Popup>
      <Popup frame={f} from={12} className="gauge">
        <svg width="530" height="530" viewBox="0 0 530 530" fill="none">
          <circle cx="265" cy="265" r="230" stroke="#405350" strokeWidth="28" />
          <circle cx="265" cy="265" r="230" stroke="#f2b68f" strokeWidth="28" />
          <circle cx="265" cy="265" r="230" pathLength="1000" stroke="#b5d6c1" strokeWidth="28"
            transform="rotate(-90 265 265)" strokeDasharray={1000*(1-5*p/85.5)+' 1000'} />
          <circle cx="265" cy="265" r="202" pathLength="360" stroke="#b5d6c1" strokeWidth="9" strokeDasharray=".4 3.6" />
        </svg>
        <div><small>每周自习余量</small><h3>{(85.5-hours).toFixed(1)}</h3><small>小时</small></div>
      </Popup>
      <Popup frame={f} from={19} className="load-result">
        <small>每周高负荷天数</small>
        <h3>0 <span>→</span> {days} <span>天</span></h3>
        <div className="day-ticks">{Array.from({length:7},(_,i)=><i key={i} style={{background:i<days?'#f2b68f':'#405350'}} />)}</div>
        <p>休息余量保持在 56 小时</p>
      </Popup>
    </div>
    <p className="scenario-result" style={{opacity:ease(f,119,145)}}>每周少了 <b>5 小时</b> 自习时间　·　原课表保持不变</p>
    {f<130 && <Cursor dark frame={f} points={[[25,460,737],[50,130,596],[54,130,596],[122,438,596]]} click={54} />}
  </AbsoluteFill>
}

const fields = [['姓名','林小屿'],['学院','青屿学院'],['服务时长','24 小时']]
const findings = [
  ['页数超限','实际 3 页，最多 2 页'],
  ['第 2 页泄露身份','移除姓名和学号'],
  ['支撑材料缺文件','在 ZIP 根目录补上 README.txt'],
]
export function Forms() {
  const f = useShotFrame('forms')
  const check = f >= 142
  const phase = check ? f-142 : f
  const exit = ease(f,128,142)
  return <AbsoluteFill className="paper-stage" data-shot="forms">
    <StageHeader chapter="DOCUMENTS   /   材料工作台" />
    <div className="feature-heading">
      <Popup key={String(check)} frame={phase}><h2>{check?'匿名评审，这三处要改。':'一份证明，填进下一张表。'}</h2></Popup>
    </div>
    {!check ? <div className="pair" style={{opacity:1-exit,transform:'translateY('+(-42*exit)+'px)'}}>
      <Popup frame={f} from={5} className="proof">
        <div className="folio">青屿学院　 /　 数字资产库</div>
        <h3>志愿服务证明</h3>
        {fields.map(([field,value],i)=><div className="proof-line" key={field}><span>{field}</span>
          <b style={{background:ease(f,22+16*i,35+16*i)>.5?'#dcead8':'transparent'}}>{value}</b></div>)}
        <small>树下自习角需求调研　 ·　 演示样例</small>
      </Popup>
      <Popup frame={f} from={13} className="destination soft-window">
        <div className="window-cap">校园微更新申请表<small>Word　/　字段预览</small></div>
        {fields.map(([field,value],i)=>{
          const x = ease(f,34+i*16,60+i*16)
          return <div className="mapped" key={field}><span>{field}</span><b style={{opacity:x,transform:'translateX('+mix(-126,0,x)+'px)'}}>{value}</b><i style={{opacity:x}}>✓</i></div>
        })}
        <p style={{opacity:ease(f,87,101)}}>核对后导出 ZIP　 ·　 申请表 ＋ 证明原件</p>
      </Popup>
      <svg className="wire" width="330" height="400" viewBox="0 0 330 400">
        {fields.map(([field],i)=><path key={field} d={`M5 ${134+72*i} C160 ${134+72*i} 150 ${44+90*i} 320 ${44+90*i}`}
          pathLength="1" strokeDasharray="1" strokeDashoffset={1-ease(f,21+i*16,47+i*16)} fill="none" stroke="#71907b" strokeWidth="3"/>)}
      </svg>
    </div> : <div className="pair">
      <div className="pages">
        {[0,1,2].map(i=><Popup key={i} frame={phase} from={i*5} className="page">
          <b>0{i+1}</b><div className="lines"/>
          {i===1 && <strong style={{opacity:ease(phase,40,55)}}>林小屿<br/>DE000042</strong>}
          {i===2 && <em style={{opacity:ease(phase,18,33)}}>超出 1 页</em>}
        </Popup>)}
        <span>方案.pdf　 ＋　 支撑材料.zip</span>
      </div>
      <div className="checks">
        {findings.map(([title,detail],i)=><Popup frame={phase} from={17+23*i} key={title}>
          <b>0{i+1}</b><div><strong>{title}</strong><p>{detail}</p></div>
        </Popup>)}
      </div>
    </div>}
  </AbsoluteFill>
}

export function Campus() {
  const f = useShotFrame('campus')
  const p = ease(f,107,190)
  return <AbsoluteFill className="paper-stage" data-shot="campus">
    <StageHeader chapter="组会与赶课　 /　 空闲时段求交集" />
    <div className="feature-heading"><Popup frame={f}><h2>四个人，哪一刻都有空？</h2></Popup></div>
    <div className="pair campus-pair">
      <Popup frame={f} from={6} className="availability soft-window">
        <div className="window-cap">组会回填<small>12 月 8 日　 /　4 人</small></div>
        {['','14:00','16:00'].map((time,i)=><div key={time} className={'matrix row'+i} style={{background:i===2&&f>74?'#e0ebdd':''}}>
          <strong>{time}</strong>
          {['小屿','小林','阿橙','小乔'].map((name,j)=>i===0?<span key={j}>{name}</span>:
            <b key={j} style={{opacity:ease(f,18+10*j+10*i,30+10*j+10*i)}}>{i===1&&j%2?'—':'✓'}</b>)}
        </div>)}
        <h3 style={{opacity:ease(f,78,94)}}>16:00　四人都能来</h3>
      </Popup>
      <Popup frame={f} from={80} className="journey">
        <small>午间赶课　 /　 12:30 上课</small>
        <h3>最晚几点出发？</h3>
        <svg width="700" height="155" viewBox="0 0 700 155">
          <path d="M22 122 H220 C295 122 305 32 380 32 H678" stroke="#657972" fill="none" strokeWidth="6" />
          <path d="M22 122 H220 C295 122 305 32 380 32 H678" fill="none" strokeWidth="6" stroke="#b7d7bd" pathLength="1" strokeDasharray="1" strokeDashoffset={1-p}/>
          <circle r="14" cx="22" cy="122" fill="#bbdbbf"/><circle r="14" cx="678" cy="32" fill="#f2b68f"/>
          <circle r="10" fill="white" style={{offsetPath:"path('M22 122 H220 C295 122 305 32 380 32 H678')",offsetDistance:p*100+'%'}}/>
        </svg>
        <p>按校区面积、步速和缓冲时间估算</p>
        <strong style={{opacity:ease(f,125,150)}}>12:26 <span>步行约 2–4 分钟</span></strong>
      </Popup>
    </div>
  </AbsoluteFill>
}
