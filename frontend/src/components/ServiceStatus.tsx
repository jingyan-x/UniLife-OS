import { useEffect, useState } from 'react'
import { API_ORIGIN, fetchHealth } from '../api/health'
import type { HealthResponse } from '../types/api'

type Connection = { state: 'checking' } | { state: 'online'; health: HealthResponse } | { state: 'offline'; detail: string }

export function ServiceStatus() {
  const [attempt, setAttempt] = useState(0)
  const [connection, setConnection] = useState<Connection>({ state: 'checking' })

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    const timer = window.setTimeout(() => controller.abort(), 6000)
    setConnection({ state: 'checking' })
    fetchHealth(controller.signal)
      .then(health => { if (active) setConnection({ state: 'online', health }) })
      .catch((error: unknown) => {
        if (active) setConnection({ state: 'offline', detail: error instanceof TypeError
          ? '请确认本机 API 已启动，再试一次。'
          : controller.signal.aborted ? '连接超时，请重试。' : String(error) })
      })
      .finally(() => window.clearTimeout(timer))
    return () => { active = false; window.clearTimeout(timer); controller.abort() }
  }, [attempt])

  return (
    <section aria-label="服务连接" className="border-y border-[#bcb0a0] py-7">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div role="status" aria-live="polite">
          <h2 className="text-xl font-semibold">
            {connection.state === 'online' ? '后端已连接' : connection.state === 'checking' ? '正在连接后端…' : '连接失败'}
          </h2>
          <p className="mt-1 text-sm text-[#63584e]">
            {connection.state === 'offline' ? connection.detail : connection.state === 'online'
              ? `UniLife API · v${connection.health.api_version}` : API_ORIGIN}
          </p>
        </div>
        <button onClick={() => setAttempt(value => value + 1)} disabled={connection.state === 'checking'}
          className="rounded-full border border-[#826e60] px-5 py-2 text-sm hover:bg-[#ede5da] focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-50">
          重新检测
        </button>
      </div>
      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 text-sm">
        <code className="break-all">{API_ORIGIN}/api/health</code>
        <a className="text-[#832e30] underline underline-offset-4" href={`${API_ORIGIN}/docs`}>接口文档 ↗</a>
      </div>
    </section>
  )
}
