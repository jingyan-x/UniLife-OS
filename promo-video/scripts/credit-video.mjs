import { execFileSync } from 'node:child_process'
import { renameSync, rmSync } from 'node:fs'
import { resolve } from 'node:path'
import { RenderInternals } from '@remotion/renderer'

const ffmpeg = RenderInternals.getExecutablePath({
  type: 'ffmpeg', indent: false, logLevel: 'error', binariesDirectory: null,
})
const video = resolve(process.argv[2] ?? 'out/unilife-os-promo.mp4')
const draft = video + '.credited.mp4'
import { credit } from './score.mjs'
try {
  execFileSync(ffmpeg, [
    '-v', 'error', '-y', '-i', video, '-map', '0:v:0', '-map', '0:a:0', '-c', 'copy',
    '-movflags', '+faststart', '-metadata', 'title=UniLife-OS', '-metadata', `comment=${credit}`, draft,
  ], { stdio: 'inherit' })
  renameSync(draft, video)
} finally {
  rmSync(draft, { force: true })
}
