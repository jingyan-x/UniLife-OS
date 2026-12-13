import { Easing, interpolate, spring, useCurrentFrame } from 'remotion'
import timeline from './timeline.json'

export const FPS = timeline.fps
export const useShotFrame = (id: string) => {
  const frame = useCurrentFrame()
  const shot = timeline.shots.find(item => item.id === id)
  return shot ? frame * shot.motionSeconds / shot.seconds : frame
}
export const ease = (frame: number, start: number, end: number) =>
  interpolate(frame, [start, end], [0, 1], {
    extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.bezier(.2, .7, .25, 1),
  })

export const pop = (frame: number, delay = 0) => spring({
  frame: Math.max(0, frame - delay), fps: FPS, durationInFrames: 32,
  config: { damping: 17, mass: .78, stiffness: 145 },
})

export const mix = (a: number, b: number, p: number) => a + (b - a) * p
