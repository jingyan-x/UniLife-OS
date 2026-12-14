import { AbsoluteFill } from 'remotion'
import { Cursor, Popup, StageHeader } from '../components/Visuals'
import { ease, useShotFrame } from '../motion'

export function Finance() {
  const f = useShotFrame('finance')
  const approved = f >= 102
  const queried = f >= 147
  const message = '记一笔奶茶 18 元，再看看本月预算还剩多少。'
  return <AbsoluteFill className="dark-stage">
    <StageHeader dark chapter="生活账本　 /　 Pydantic AI · ReAct 工具循环" />
    <div className="feature-heading"><Popup frame={f}><h2>记完这笔，还能花多少？</h2></Popup></div>
    <div className="pair ledger">
      <div className="request">
        <div>{message.slice(0,Math.floor(f/1.7))}<i /></div>
        <Popup frame={f} from={43} className="receipt">
          <small>{approved?'✓ 已记入账本':'请确认这笔支出'}</small>
          <div>奶茶　·　餐饮 <b>− ¥18</b></div>
          {approved?<p>{queried?'✓ 已重新查询本月预算':'正在读取最新账本…'}</p>:<b>确认记账</b>}
        </Popup>
      </div>
      <Popup frame={f} from={7} className="money">
        <small>{queried?'本月剩余预算':'记账前的剩余预算'}</small>
        <strong key={String(queried)} style={{display:"block", transform:"scale("+(1+.06*Math.sin(Math.PI*ease(f,147,169)))+")",color:queried?'#c4e4bd':'#fffaf0'}}>¥{queried?332:350}</strong>
        <div><i style={{width:(12.5+4.5*ease(f,147,166))+'%'}} /></div>
        <p>预算 ¥400　 /　 已支出 ¥{queried?68:50}</p>
      </Popup>
    </div>
    <div className="tool-trail">
      {['识别两项请求','等待你确认','写入账本','重新查询余额'].map((step,i)=>
        <span key={step} style={{opacity:f>=[5,43,102,147][i]?1:.38}}>
          {i>0 && <em>→</em>}{step}
        </span>)}
    </div>
    {f<102 && <Cursor frame={f} points={[[56,851,808],[95,262,700],[102,262,700]]} click={96} />}
  </AbsoluteFill>
}

const entries = [
  ['训练记录','跑步','30 分钟','3.5 公里','本周运动 2 / 3 天'],
  ['今日待办','实验报告','已完成','提交初稿','剩下 1 项待办'],
  ['周末旅行','去广州','已装包','充电器','还要带学生证'],
]
export function Daily() {
  const f=useShotFrame('daily')
  return <AbsoluteFill className="paper-stage">
    <StageHeader chapter="DAILY LIFE　 /　 生活记录" />
    <div className="feature-heading"><Popup frame={f}><h2>下课后，也有几件小事。</h2></Popup></div>
    <div className="pair daily">
      {entries.map(([title,name,value,detail,summary],i)=>{
        const at=22+48*i
        const p=ease(f,at,at+23)
        return <Popup key={title} frame={f} from={at-20} className="life-item">
          <small>0{i+1}　　 {title}</small>
          <svg viewBox="0 0 100 100" width="148" height="148" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="50" cy="50" r="45" opacity=".13" strokeWidth="5"/>
            <circle cx="50" cy="50" r="45" strokeWidth="5" transform="rotate(-90 50 50)" pathLength="1" strokeDasharray="1" strokeDashoffset={1-p*(i===0?2/3:1)}/>
            <path d={['M20 52H36L44 30L56 70L64 47H80','M30 50L44 64L72 35','M27 41H73V70H27Z M40 41V32H60V41 M39 50V61 M61 50V61'][i]} strokeWidth="4" pathLength="1" strokeDasharray="1" strokeDashoffset={1-p}/>
          </svg>
          <h3>{name}</h3>
          <div style={{opacity:p}}>{detail}　·　{value}</div>
          <p style={{opacity:ease(f,at+13,at+32)}}>{summary}</p>
        </Popup>
      })}
    </div>
  </AbsoluteFill>
}
