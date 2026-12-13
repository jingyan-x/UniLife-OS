import type { ReactNode } from 'react'
import { Img, getStaticFiles, staticFile } from 'remotion'
import { ease, mix, pop } from '../motion'

export function Ring({ size = 26 }: { size?: number }) {
  return <span className="brand-ring" style={{ width: size, height: size }} />
}

export function StageHeader({ chapter, dark = false }: { chapter: string; dark?: boolean }) {
  return <div className={`stage-head ${dark ? 'light-ink' : ''}`}>
    <div className="flex items-center gap-3"><Ring /><span>UniLife OS</span></div>
    <span className="eyebrow">{chapter}</span>
  </div>
}

export function Screenshot({ file, alt, width, height, left = 0, top = 0, fallback }: {
  file: string; alt: string; width: number; height?: number; left?: number; top?: number; fallback: ReactNode
}) {
  if (!getStaticFiles().some(asset => asset.name === file)) return <>{fallback}</>
  return <Img src={staticFile(file)} alt={alt} className="screenshot" style={{ width, height, left, top }} />
}

export function Popup({ children, frame, from = 0, className = '' }: {
  children: ReactNode; frame: number; from?: number; className?: string
}) {
  const p = pop(frame, from)
  return <div className={className}
    style={{ opacity: ease(frame, from, from + 11), transform: `translateY(${(1 - p) * 36}px) scale(${mix(.965, 1, p)})` }}>
    {children}
  </div>
}

export function Cursor({ frame, points, click, dark = false }: {
  frame: number; points: readonly (readonly [number, number, number])[]; click?: number; dark?: boolean
}) {
  let [_, x, y] = points[0]
  for (let i = 1; i < points.length; i++) {
    const [start, sx, sy] = points[i - 1]
    const [end, ex, ey] = points[i]
    const p = ease(frame, start, end)
    x = mix(sx, ex, p)
    y = mix(sy, ey, p)
    if (frame <= end) break
  }
  const ripple = click === undefined ? 0 : ease(frame, click, click + 23)
  const press = click === undefined ? 1 : 1 - .22 * ease(frame, click - 3, click + 2) * (1 - ease(frame, click + 2, click + 11))
  return <div aria-hidden className={`virtual-cursor ${dark ? 'cursor-dark' : ''}`}
    style={{ left: x, top: y, opacity: ease(frame, points[0][0], points[0][0] + 10) }}>
    {click !== undefined && frame >= click && frame <= click + 23 && <i style={{
      opacity: 1 - ripple, transform: `translate(-50%, -50%) scale(${mix(.2, 1.55, ripple)})`,
    }} />}
    <span style={{ transform: `scale(${press})` }}><b /></span>
  </div>
}
