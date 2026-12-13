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
import timeline from './timeline.json'

const scenes: Record<string, ComponentType> = {
  chaos: Chaos, reveal: Reveal, sync: Sync, memory: Memory, notice: Notice,
  whatif: WhatIf, forms: Forms, campus: Campus, release: Release,
}
const duration = timeline.shots.reduce((total, scene) => total + scene.seconds * FPS, 0)

function Shot({ Scene, index, frames }: { Scene: ComponentType; index: number; frames: number }) {
  const frame = useCurrentFrame()
  const inVeil = index === 0 ? 0 : .8 * (1 - ease(frame, 0, 10))
  const outVeil = index === timeline.shots.length - 1 ? 0 : .82 * ease(frame, frames - 9, frames - 1)
  return <AbsoluteFill className="stage">
    <Scene />
    <AbsoluteFill style={{ background: '#111012', opacity: inVeil + outVeil, pointerEvents: 'none' }} />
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
