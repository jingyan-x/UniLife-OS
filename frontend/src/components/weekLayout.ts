import { shift } from '../api/data'
import type { Block } from '../types/api'

export interface CalendarEntry {
  blocks: Block[]
  start: number
  end: number
  lane: number
  lanes: number
}

// A display convention for short passing breaks. The scheduler keeps the individual lessons.
const shortBreak = 10
const minutesPerDay = 1440

function sameCourse(a: Block, b: Block) {
  return a.kind === 'class' && b.kind === 'class' && !!a.school && a.school === b.school &&
    !!a.course_id && a.course_id === b.course_id && a.title === b.title &&
    a.location === b.location && a.teacher === b.teacher && a.cognitive_load === b.cognitive_load
}

function layoutDay(entries: CalendarEntry[]) {
  entries.sort((a, b) => a.start - b.start || b.end - a.end || a.blocks[0].id.localeCompare(b.blocks[0].id))
  const joined: CalendarEntry[] = []
  const lastCourse = new Map<string, CalendarEntry>()
  let occupiedUntil = -1
  for (const entry of entries) {
    const block = entry.blocks[0]
    const key = block.kind === 'class' && block.school ? block.course_id : null
    const last = key ? lastCourse.get(key) : undefined
    if (last && entry.start >= last.end && entry.start - last.end <= shortBreak &&
        (entry.start === last.end || occupiedUntil <= last.end) &&
        sameCourse(last.blocks[0], block)) {
      last.blocks.push(block)
      last.end = entry.end
    } else {
      joined.push(entry)
      if (key) lastCourse.set(key, entry)
    }
    occupiedUntil = Math.max(occupiedUntil, entry.end)
  }

  // Only events connected by an overlap share column widths. Touching intervals can reuse a lane.
  let first = 0
  while (first < joined.length) {
    const ends: number[] = []
    let until = joined[first].end
    let next = first
    while (next < joined.length && joined[next].start < until) {
      const entry = joined[next++]
      const free = ends.findIndex(end => end <= entry.start)
      entry.lane = free === -1 ? ends.length : free
      ends[entry.lane] = entry.end
      until = Math.max(until, entry.end)
    }
    for (let i = first; i < next; i++) joined[i].lanes = ends.length
    first = next
  }
  return joined
}

export function layoutWeek(week: string, blocks: Block[]) {
  const days = Array.from({ length: 7 }, (_, i) => ({
    date: shift(week, i), entries: [] as CalendarEntry[],
  }))
  const midnight = Date.parse(week + 'T00:00:00+08:00')
  for (const block of blocks) {
    const from = (Date.parse(block.start) - midnight) / 60000
    const to = (Date.parse(block.end) - midnight) / 60000
    const first = Math.max(0, Math.floor(from / minutesPerDay))
    const stop = Math.min(7, Math.ceil(to / minutesPerDay))
    for (let i = first; i < stop; i++) {
      const start = Math.max(0, from - i * minutesPerDay)
      const end = Math.min(minutesPerDay, to - i * minutesPerDay)
      if (end > start) days[i].entries.push({ blocks: [block], start, end, lane: 0, lanes: 1 })
    }
  }
  let startHour = 8, endHour = 18
  for (const day of days) {
    day.entries = layoutDay(day.entries)
    for (const entry of day.entries) {
      startHour = Math.min(startHour, Math.floor(entry.start / 60))
      endHour = Math.max(endHour, Math.ceil(entry.end / 60))
    }
  }
  return { days, startHour, endHour }
}

export function clock(minutes: number) {
  const digits = (n: number) => String(Math.floor(n)).padStart(2, '0')
  return digits(minutes / 60) + ':' + digits(minutes % 60)
}
