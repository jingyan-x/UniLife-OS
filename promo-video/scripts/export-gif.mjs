import { execFileSync } from 'node:child_process'
import { statSync, renameSync, rmSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { RenderInternals } from '@remotion/renderer'

const input = fileURLToPath(new URL('../out/unilife-os-promo.mp4', import.meta.url))
const output = fileURLToPath(new URL('../../docs/assets/demo.gif', import.meta.url))
const draft = fileURLToPath(new URL('../out/demo-preview.gif', import.meta.url))
const ffmpeg = RenderInternals.getExecutablePath({
  type: 'ffmpeg', indent: false, logLevel: 'error', binariesDirectory: null,
})
const maxBytes = 5_000_000
const { shots } = JSON.parse(readFileSync(new URL('../src/timeline.json', import.meta.url), 'utf8'))
const scene = shots.findIndex(shot => shot.id === 'memory')
const start = shots.slice(0, scene).reduce((sum, shot) => sum + shot.seconds, 0)

// The complete Chat scene. Reduce frame rate or color depth if the README budget needs it.
let exported = false
try {
  for (const [fps, colors] of [[12, 80], [10, 64], [8, 48]]) {
    execFileSync(ffmpeg, [
      '-hide_banner', '-loglevel', 'error', '-y', '-ss', String(start), '-i', input, '-t', String(shots[scene].seconds),
      '-filter_complex',
      `[0:v]scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=${colors}:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle`,
      '-r', String(fps), '-loop', '0', draft,
    ], { stdio: 'inherit' })
    const bytes = statSync(draft).size
    if (bytes < maxBytes) {
      renameSync(draft, output)
      console.log(`README preview: ${bytes.toLocaleString()} bytes, 960 px wide, ${fps} fps`)
      exported = true
      break
    }
  }
  if (!exported) throw new Error('GIF still exceeds 5 MB after all compression settings.')
} finally {
  rmSync(draft, { force: true })
}
