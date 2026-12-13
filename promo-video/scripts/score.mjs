/** Tideglass — 120 BPM, one bar per two seconds. All oscillators are synthesized locally. */
export const credit = 'Tideglass | UniLife-OS original score and interface sounds'
export function score(add, tone, smooth, duration) {
  const hz = n => 440 * 2 ** ((n - 69) / 12)
  const chord = [
    [41, 57, 60, 64, 67], [43, 55, 59, 62, 69],
    [33, 55, 60, 64, 71], [36, 55, 59, 62, 64],
  ]
  function key(at, note, gain, pan, decay = 2.7) {
    const f = hz(note)
    add(at, 2.6, pan, pan * .5, t =>
      gain * smooth(t / .012) * Math.exp(-t * decay) *
      (tone(f, t) + .32 * tone(f * 1.002, t) + Math.exp(-t * 6) *
        (.35 * tone(f * 2, t) + .11 * tone(f * 3.003, t))))
  }
  function pad(at, notes, length, gain) {
    notes.slice(1).forEach((note, i) => {
      const f = hz(note), pan = i % 2 ? .53 : -.53
      add(at, length, pan, -pan * .33, t =>
        gain * smooth(t / .4) * smooth((length - t) / .88) *
        (tone(f * .998, t) + .74 * tone(f * 1.002, t) + .15 * tone(2*f, t)))
    })
  }
  let seed = 71
  function tick(at, gain, length, pan) {
    let last = 0
    add(at, length, pan, pan, t => {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
      const x = seed / 2147483648 - 1, high = x - last
      last = x
      return gain * high * smooth(t / .003) * Math.exp(-5*t/length)
    })
  }
  pad(0, chord[2], 4.8, .015)
  for (let i = 0; i < 8; i++) key(i/2, [52,59,60,55][i%4], .055, .24, 4)
  pad(5, chord[0], 3.5, .023)
  for (const [i,n] of [60,67,69,76].entries()) key(5+i*.25, n, .09, -.3+i*.2, 1.5)
  const motifs = [[3,1,2,4], [2,1,3,2], [3,2,1,2], [2,3,4,1]]
  for (let at = 6, b = 0; at < duration-3; at+=2, b++) {
    const c = (b+2)%4, notes = chord[c]
    const rest = at < 8 || at === 32 || at === 40 || at === 68
    const lift = at >= 42 && at < 68
    const gain = at >= 20 && at < 42 ? .78 : 1
    pad(at, notes, 2.85, .016*gain)
    for (const beat of [0,1.25]) {
      const f = hz(notes[0]), len = beat ? .7 : 1.16
      add(at+beat, len, 0, 0, t => .14 * gain * smooth(t/.04) *
        smooth((len-t)/.22) * Math.exp(-t*1.5) * (tone(f,t)+.28*tone(2*f,t)))
    }
    const pattern = motifs[c]
    ;[0,.375,.875,1.5].forEach((off,i) => {
      if (rest && i > 0) return
      const n = notes[pattern[i]] + (lift && i===2 ? 12 : 0)
      const p = i%2 ? .28 : -.3
      key(at+off,n,.068*gain,p)
      key(at+off+.375,n,.018*gain,-p)
    })
    if (rest) continue
    for (const off of (lift ? [0,.75,1,1.625] : [0,1])) {
      add(at+off,.36,0,0,t => (off%1 ? .082 : .19)*smooth(t/.003)*Math.exp(-13*t)*
        Math.sin(2*Math.PI*(57*t+1.85*(1-Math.exp(-43*t)))))
    }
    for (const off of [.5,1.5]) {
      tick(at+off,.037,.18,-.15)
      add(at+off,.15,0,0,t => .046*smooth(t/.004)*tone(196,t)*Math.exp(-32*t))
    }
    for(let i=0;i<4;i++) tick(at+.25+.5*i,.016*gain,.084,i%2 ? .4 : -.4)
  }
  const end = duration-3
  pad(end,[36,52,55,60,64],3,.023)
  ;[48,55,64,72].forEach((n,i)=>key(end+i*.1,n,.079,i*.2-.3,1.36))
}
