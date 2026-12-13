import { useCurrentFrame } from 'remotion'
import { ease } from '../motion'

export function SubtitleBar({ zh, en, frames }: { zh: string; en: string; frames: number }) {
  const frame = useCurrentFrame()
  const opacity = ease(frame, 2, 12) * (1 - ease(frame, frames - 13, frames - 1))
  return <div className="subtitle-slot">
    <div className="subtitle-bar" style={{ opacity, transform: `translateY(${(1 - opacity) * 9}px)` }}>
      <p lang="zh-CN">{zh}</p>
      <p lang="en">{en}</p>
    </div>
  </div>
}
