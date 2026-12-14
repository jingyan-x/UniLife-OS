import { useCurrentFrame } from 'remotion'
import { ease } from '../motion'

export function SubtitleBar({ zh, en, frames, next }: { zh: string; en: string; frames: number; next?: {at:number;zh:string;en:string} }) {
  const frame = useCurrentFrame()
  const line = next && frame >= next.at ? next : {zh,en}
  const switchFade = next ? ease(Math.abs(frame-next.at),0,7) : 1
  const opacity = switchFade * ease(frame, 2, 12) * (1 - ease(frame, frames - 13, frames - 1))
  return <div className="subtitle-slot">
    <div className="subtitle-bar" style={{ opacity, transform: `translateY(${(1 - opacity) * 9}px)` }}>
      <p lang="zh-CN">{line.zh}</p>
      <p lang="en">{line.en}</p>
    </div>
  </div>
}
