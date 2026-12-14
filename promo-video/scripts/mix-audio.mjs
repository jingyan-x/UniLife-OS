import { score, credit } from './score.mjs'
import { execFileSync } from 'node:child_process'
import { mkdirSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { RenderInternals } from '@remotion/renderer'

const ffmpeg = RenderInternals.getExecutablePath({
  type: 'ffmpeg', indent: false, logLevel: 'error', binariesDirectory: null,
})
const output = new URL('../assets/promo-soundtrack.m4a', import.meta.url)
const timeline = JSON.parse(readFileSync(new URL('../src/timeline.json', import.meta.url), 'utf8'))
const seconds = timeline.shots.reduce((sum, shot) => sum + shot.seconds, 0)
const sampleRate = 48_000
const frames = seconds * sampleRate
const smooth = p => {
  const t = Math.max(0, Math.min(1, p))
  return t * t * (3 - 2 * t)
}
const tone = (frequency, t) => Math.sin(2 * Math.PI * frequency * t)
const mix = new Float32Array(frames * 2)
score(add, tone, smooth, seconds)
for (let i=0; i<frames; i++) {
  const fade = smooth((frames-i)/sampleRate/1.25)
  mix[2*i] *= fade
  mix[2*i+1] *= fade
}

function add(start, length, panFrom, panTo, sample) {
  const offset = Math.round(start * sampleRate)
  const count = Math.ceil(length * sampleRate)
  for (let n = 0; n < count && offset + n < frames; n++) {
    const t = n / sampleRate
    const pan = panFrom + (panTo - panFrom) * smooth(t / length)
    const angle = (pan + 1) * Math.PI / 4
    const value = sample(t) * smooth((length - t) / .032)
    mix[(offset + n) * 2] += value * Math.cos(angle)
    mix[(offset + n) * 2 + 1] += value * Math.sin(angle)
  }
}

let seed = 17823
function noise() {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
  return seed / 2147483648 - 1
}

function tap(at, pan, gain = .027, frequency = 550) {
  let filtered = 0
  add(at, .105, pan, pan, t => {
    filtered += (.74 * noise() - filtered) * .23
    return gain * smooth(t / .003) * Math.exp(-t * 49) * (tone(frequency, t) * .55 + filtered * .81)
  })
}

function air(at, length, from, to, gain) {
  let slow = 0, fast = 0
  add(at, length, from, to, t => {
    const n = noise()
    slow += (n - slow) * .016
    fast += (n - fast) * .095
    return gain * Math.sin(Math.PI * t / length) ** 2 * (fast - slow)
  })
}

function confirm(at, pan, gain = .026) {
  for (const [delta, hz] of [[0, 523.25], [.085, 659.25]]) {
    add(at + delta, .55, pan, pan, t => gain * smooth(t / .016) * Math.exp(-t * 8.5)
      * (tone(hz, t) + .14 * tone(hz * 2, t)))
  }
}

// Retimes cues whenever a scene's duration changes, using its animation frame numbers.
function cue(id, frame) {
  const index = timeline.shots.findIndex(shot => shot.id === id)
  const { seconds, motionSeconds } = timeline.shots[index]
  const start = timeline.shots.slice(0, index).reduce((sum, shot) => sum + shot.seconds, 0)
  return start + frame / timeline.fps * seconds / motionSeconds
}
tap(cue('chaos', 7), -.4, .024, 470)
tap(cue('chaos', 27), .4, .023, 610)
tap(cue('chaos', 56), -.25, .021, 530)
air(cue('chaos', 137), .78, .42, 0, .16)
air(cue('reveal', 74), .72, .57, .24, .085)
tap(cue('sync', 82), .31)
confirm(cue('sync', 162), .25, .019)
for (let i = 0; i < 11; i++) tap(cue('memory', 23 + 5 * i), .47, .016, 410 + 47 * (i % 4))
tap(cue('memory', 87), .47, .023)
tap(cue('memory', 199), .48, .037)
air(cue('memory', 200), .9, .58, -.48, .145)
confirm(cue('memory', 231), -.40)
air(cue('notice', 24), 1.35, -.46, -.19, .09)
tap(cue('notice', 83), -.26, .023, 418)
tap(cue('notice', 245), .32, .036)
confirm(cue('notice', 260), .34)
confirm(cue('whatif', 114), .15, .018)
for (const frame of [47,63,79]) tap(cue('forms', frame), .28, .024)
for (const frame of [159,182,205]) tap(cue('forms', frame), 0, .025)
confirm(cue('campus', 88), .30, .017)
tap(cue('finance', 96), -.4, .041)
confirm(cue('finance', 147), .3, .025)
for (const [i, frame] of [33,81,129].entries()) tap(cue('daily', frame), (i-1)*.42, .028, 440+i*110)
confirm(cue('release', 14), 0, .014)

const pcm = Buffer.alloc(44 + mix.length * 2)
pcm.write('RIFF', 0)
pcm.writeUInt32LE(pcm.length - 8, 4)
pcm.write('WAVEfmt ', 8)
pcm.writeUInt32LE(16, 16)
pcm.writeUInt16LE(1, 20)
pcm.writeUInt16LE(2, 22)
pcm.writeUInt32LE(sampleRate, 24)
pcm.writeUInt32LE(sampleRate * 4, 28)
pcm.writeUInt16LE(4, 32)
pcm.writeUInt16LE(16, 34)
pcm.write('data', 36)
pcm.writeUInt32LE(mix.length * 2, 40)
for (let i = 0; i < mix.length; i++) {
  const sample = mix[i] * 2 // +6 dB for room playback, with a peak guard
  if (Math.abs(sample) > .9) throw new Error('Mix exceeded the peak budget.')
  pcm.writeInt16LE(Math.round(sample * 32767), 44 + i * 2)
}
mkdirSync(new URL('.', output), { recursive: true })
execFileSync(ffmpeg, [
  '-v', 'error', '-y', '-f', 'wav', '-i', '-',
  '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', '-f', 'mp4',
  '-metadata', 'title=UniLife-OS promo soundtrack',
  '-metadata', 'artist=UniLife-OS', '-metadata', `comment=${credit}`,
  fileURLToPath(output),
], { input: pcm, stdio: ['pipe', 'inherit', 'inherit'] })
