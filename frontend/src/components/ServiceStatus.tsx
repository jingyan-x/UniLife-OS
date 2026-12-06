import { useEffect, useState } from 'react'
import { fetchHealth } from '../api/health'

export function ServiceStatus({ onRetry }: { onRetry: () => void }) {
  const [attempt, setAttempt] = useState(0)
  const [state, setState] = useState('checking')
  useEffect(() => {
    const controller = new AbortController()
    let mounted = true
    const timer = window.setTimeout(() => controller.abort(), 6000)
    setState('checking')
    fetchHealth(controller.signal)
      .then(() => {
        if (mounted) setState('online')
      })
      .catch(() => {
        if (mounted) setState('offline')
      })
      .finally(() => clearTimeout(timer))
    return () => {
      mounted = false
      clearTimeout(timer)
      controller.abort()
    }
  }, [attempt])
  return (
    <div className="service">
      <span role="status">
        <i className={'light ' + state} />
        {state === 'online' ? '后端已连接' : state === 'offline' ? '连接失败' : '连接中…'}
      </span>
      <button
        title="重新检测"
        aria-label="重新检测"
        disabled={state === 'checking'}
        onClick={() => {
          setAttempt((n) => n + 1)
          onRetry()
        }}
      >
        ↻
      </button>
    </div>
  )
}
