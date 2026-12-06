import type { AgentRequest, RunEvent } from '../types/api'
import { API_ORIGIN, check, json } from './client'

// The POST, request ID and cursor are reused on reconnect, including after a split UTF-8 frame.
export async function readStream(
  request: AgentRequest,
  cursor: number,
  signal: AbortSignal,
  receive: (id: number, event: RunEvent) => void,
) {
  const response = await check(
    await fetch(API_ORIGIN + '/api/agent/stream', {
      ...json('POST', request),
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        'Last-Event-ID': String(cursor),
      },
      signal,
    }),
  )
  if (!response.body || !response.headers.get('content-type')?.startsWith('text/event-stream'))
    throw new Error('服务没有返回执行流。')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let remaining = ''
  try {
    while (true) {
      const part = await reader.read()
      if (part.done) throw new Error('连接已中断。')
      remaining += part.value
      let boundary
      while ((boundary = /\r?\n\r?\n/.exec(remaining))) {
        const lines = remaining.slice(0, boundary.index).split(/\r?\n/)
        remaining = remaining.slice(boundary.index + boundary[0].length)
        const data = lines
          .filter((line) => line.startsWith('data:'))
          .map((line) => line.slice(5).trimStart())
          .join('\n')
        if (!data) continue
        const id = Number(lines.find((line) => line.startsWith('id:'))?.slice(3))
        if (!Number.isSafeInteger(id) || id < 1) throw new Error('执行流缺少事件编号。')
        if (id <= cursor) continue
        const event: RunEvent = JSON.parse(data)
        receive(id, event)
        cursor = id
        if (event.type === 'done' || event.type === 'error') return
      }
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
