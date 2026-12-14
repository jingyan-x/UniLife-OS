// Between Classes. Four beats per bar at 120 BPM, with slightly late offbeats.
// The voicings share inner notes so a change of scene doesn't reset the harmony.
export const credit = 'Between Classes | UniLife-OS original score and interface sounds'
export function score(add, tone, smooth, duration) {
  const hz = n => 440 * 2 ** ((n - 69) / 12)
  const chords = {
    F: [41, 57, 60, 64, 67], G: [43, 55, 59, 62, 69],
    E: [40, 55, 59, 62, 67], A: [33, 55, 60, 64, 71],
    D: [38, 53, 60, 64, 69], C: [36, 55, 59, 62, 64],
    B: [34, 53, 57, 60, 62], S: [43, 53, 57, 60, 64],
  }
  const bars = 'DA' + 'CFGE' + 'FEAD' + 'FGEA' + 'DBSC' +
    'FEAD' + 'SBFE' + 'ADGS' + 'FGEA' + 'DSC'
  // Seeded noise keeps the brushes identical across renders.
  let seed = 104729
  const random = () => (seed = Math.imul(48271, seed) >>> 0) / 2147483648 - 1
  function keys(at, n, velocity, length, pan) {
    const f = hz(n)
    add(at, length, pan, pan, t => {
      const phase = t * f * 2 * Math.PI
      const bell = Math.sin(phase + .73 * Math.exp(-9*t) * Math.sin(phase * 2.002))
      return velocity * smooth(t/.006) * smooth((length-t)/.15) * Math.exp(-1.72*t) *
        (bell + .32*tone(f*.998,t) + .21*tone(f*2,t)*Math.exp(-5*t))
    })
  }
  // A short, picked sound with staggered harmonic decay and a stereo answer.
  function pick(at, n, gain, pan) {
    const f = hz(n)
    for (const [offset,level,side] of [[0,1,pan],[.016,.29,-pan],[.275,.16,-pan]]) {
      add(at+offset,1.16,side,side,t => {
        const u = t + .0001*(1-Math.exp(-41*t))
        return gain*level*smooth(t/.003)*Math.exp(-4.2*t)*
          (tone(f,u)+.44*tone(f*2.002,u)*Math.exp(-3*t)+
           .33*tone(f*3.004,u)*Math.exp(-9*t)+.11*tone(f*5.008,u)*Math.exp(-15*t))
      })
    }
  }
  function bass(at, n, len, v) {
    const f = hz(n)
    add(at,len,0,0,t => v*smooth(t/.009)*smooth((len-t)/.07)*Math.exp(-1.7*t)*
      (tone(f,t)+.41*tone(2*f,t)+.2*tone(f*3,t)*Math.exp(-6*t)))
  }
  function brush(at, len, vol, pan, softness) {
    let low = 0, high = 0
    add(at,len,pan,pan,t => {
      const x = random()
      low += (x-low)*.11
      high += (x-high)*softness
      return vol*(high-low)*smooth(t/.006)*Math.exp(-4*t/len)
    })
  }
  function kick(at, v) {
    add(at,.31,0,0,t=>v*smooth(t/.003)*Math.exp(-14*t)*
      Math.sin(2*Math.PI*(61*t+1.9*(1-Math.exp(-44*t)))))
  }
  const hook = [
    [[.28,69],[.52,72],[.81,76],[1.52,74]],
    [[0,71],[.77,67],[1.26,69]],
    [[.27,67],[.77,71],[1,74],[1.52,76]],
    [[.02,72],[.52,71],[.8,69]],
  ]
  for (let bar=0;bar<bars.length;bar++) {
    const start = 2*bar
    const [root,...notes] = chords[bars[bar]]
    const quiet = start < 6 || [20,26,32,40,54,68,70].includes(start)
    const lift = start >= 42 && start < 68
    const last = start === 72
    const level = quiet ? .72 : 1
    const comp = (at,len,v) => notes.forEach((n,i)=>keys(at+i*.012,n,v*level,len,(i-1.5)*.28))
    comp(start,last?3.8:1.1,last?.064:.047)
    if (last) {
      bass(start,root,2.7,.145)
      ;[67,72,76,79,84].forEach((n,i)=>pick(start+[0,.28,.52,.8,1.5][i],n,.07-i*.006,.2))
      break
    }
    if (!quiet) {
      comp(start+.78,.38,.027)
      comp(start+1.51,.48,.037)
      bass(start,root,.68,.134)
      bass(start+.774,root+12,.23,.079)
      bass(start+1.02,root,.46,.108)
      if (bar%2) bass(start+1.78,chords[bars[bar+1]][0]-1,.2,.079)
      kick(start,.21)
      kick(start+(bar%2 ? 1 : 1.26),.155)
      if (lift) kick(start+.77,.11)
      for (const beat of [.508,1.51]) {
        brush(start+beat,.19,.108,-.18,.48)
        add(start+beat,.1,-.07,-.07,t=>.054*smooth(t/.002)*Math.exp(-39*t)*
          (tone(192,t)+.37*tone(393,t)))
      }
      for(let j=0;j<8;j++) {
        const off = Math.floor(j/2)*.5+(j%2?.276:0)
        brush(start+off,.09+(j===7?.06:0),j%2?.028:.013,.32,.96)
      }
    } else {
      bass(start,root,1.2,.086)
      if (start>=20) brush(start+.5,.59,.047,.36,.58)
    }
    const lead = [6,14,42,60].find(s=>start>=s && start<s+8)
    if (lead !== undefined) {
      for (const [dt,n] of hook[(start-lead)/2]) pick(start+dt,n,.069,bar%2?.25:-.2)
    } else {
      const riff = quiet ? [1,2] : [2,1,3,0]
      riff.forEach((i,j)=>pick(start+[.27,.78,1.26,1.78][j],notes[i]+(j===3?12:0),.039*level,j%2?-.37:.37))
    }
  }
  if (duration !== 76) throw new Error('Retiming the film requires updating the 37-bar score and its tail.')
}
