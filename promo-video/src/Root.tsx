import type { ComponentType } from 'react'
import { AbsoluteFill, Composition, Html5Audio, Sequence, useCurrentFrame } from 'remotion'
import soundtrack from '../assets/promo-soundtrack.m4a'
import { SubtitleBar } from './components/SubtitleBar'
import { ease, FPS } from './motion'
import { subtitles } from './subtitles'
import { Chaos } from './scenes/Chaos'
import { Reveal } from './scenes/Reveal'
import { Sync } from './scenes/Sync'
import { Memory } from './scenes/Memory'
import { Notice } from './scenes/Notice'
import { Release } from './scenes/Release'
import { WhatIf, Forms, Campus } from './scenes/Features'
import { Finance, Daily } from './scenes/Life'
import timeline from './timeline.json'

const scenes: Record<string, ComponentType> = {
  chaos: Chaos, reveal: Reveal, sync: Sync, memory: Memory, notice: Notice,
  whatif: WhatIf, forms: Forms, campus: Campus, finance: Finance, daily: Daily, release: Release,
}
const duration = timeline.shots.reduce((total, scene) => total + scene.seconds * FPS, 0)

function Shot({ Scene, index, frames }: { Scene: ComponentType; index: number; frames: number }) {
  const frame = useCurrentFrame()
  const inVeil = index === 0 ? 0 : 1 - ease(frame, 0, 11)
  const outVeil = index === timeline.shots.length - 1 ? 0 : ease(frame, frames - 8, frames - 1)
  return <AbsoluteFill className="stage">
    <Scene />
    <AbsoluteFill style={{ background: [0,4,5,7,8,9].includes(outVeil > 0 ? index : index - 1) ? '#112523' : '#f8f5ec', opacity: inVeil + outVeil, pointerEvents: 'none' }} />
    <div style={{position:"absolute", bottom:0, left:0, height:6, background:"linear-gradient(90deg,#a56a5d,#d6b589,#86ad95)", width:100*(frame+timeline.shots.slice(0,index).reduce((n,s)=>n+s.seconds*FPS,0))/duration+"%"}} />
    <SubtitleBar {...subtitles[index]} frames={frames} />
  </AbsoluteFill>
}

function Film() {
  let from = 0
  return <AbsoluteFill style={{ backgroundColor: '#111012' }}>
    <Html5Audio src={soundtrack} />
    {timeline.shots.map(({ id, name, seconds }, index) => {
      const start = from
      const frames = seconds * FPS
      from += frames
      return <Sequence key={id} name={name}
        from={start} durationInFrames={frames}>
        <Shot Scene={scenes[id]} index={index} frames={frames} />
      </Sequence>
    })}
  </AbsoluteFill>
}

export function Root() {
  return <Composition id="UniLifePromo" component={Film} width={1920} height={1080}
    fps={FPS} durationInFrames={duration} />
}
