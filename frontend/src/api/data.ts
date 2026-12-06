import { useEffect, useState } from 'react'
import { api, explain } from './client'
import type { Page } from '../types/api'

export function useResource<T>(path: string, revision: number) {
  const [state, set] = useState<{ path: string; data?: T; error?: string }>({ path })
  useEffect(() => {
    const c = new AbortController()
    api<T>(path, { signal: c.signal })
      .then((data) => {
        if (!c.signal.aborted) set({ path, data })
      })
      .catch((e) => {
        if (!c.signal.aborted) set({ path, error: explain(e) })
      })
    return () => c.abort()
  }, [path, revision])
  return state.path === path ? state : { path }
}

export function usePages<T>(path: string, revision: number) {
  const key = path + ':' + revision
  const [next, setNext] = useState<{ key: string; cursor: string }>()
  const cursor = next?.key === key ? next.cursor : null
  const [state, set] = useState<{
    key?: string
    data?: T[]
    cursor?: string | null
    archived?: number
    error?: string
  }>({})
  useEffect(() => {
    const c = new AbortController()
    async function load() {
      const page: Page<T> & { archived_count?: number } = await api(
        path + (cursor ? '?cursor=' + encodeURIComponent(cursor) : ''),
        { signal: c.signal },
      )
      if (!c.signal.aborted)
        set((previous) => ({
          key,
          data: cursor && previous.key === key ? [...(previous.data ?? []), ...page.items] : page.items,
          cursor: page.next_cursor,
          archived: page.archived_count ?? 0,
        }))
    }
    load().catch((e) => {
      if (!c.signal.aborted) set({ error: explain(e) })
    })
    return () => c.abort()
  }, [path, key, cursor])
  return {
    ...state,
    more: !!state.cursor && state.key === key,
    moreItems: () => {
      if (state.cursor) setNext({ key, cursor: state.cursor })
    },
  }
}

const dateFormat = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})
export const campusDate = (value = new Date()) => dateFormat.format(value)
export function shift(day: string, days: number) {
  const date = new Date(day + 'T12:00:00Z')
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}
export const monday = (day = campusDate()) =>
  shift(day, -((new Date(day + 'T12:00:00Z').getUTCDay() + 6) % 7))
const timeFormat = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  year: 'numeric',
  month: 'numeric',
  day: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})
export function campusTime(value: string) {
  return timeFormat.format(new Date(value))
}
const clockFormat = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})
export function dayInterval(start: string, end: string, day: string) {
  const a = new Date(start),
    z = new Date(end)
  return (
    (campusDate(a) < day ? '00:00' : clockFormat.format(a)) +
    '–' +
    (campusDate(z) > day ? '24:00' : clockFormat.format(z))
  )
}
export const loadLabels = { low: '低负荷', medium: '中负荷', high: '高负荷' }
