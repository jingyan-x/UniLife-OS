import type { HealthResponse } from '../types/api'

export const API_ORIGIN = 'http://127.0.0.1:8000'

export async function fetchHealth(signal: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${API_ORIGIN}/api/health`, { signal, cache: 'no-store' })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  const data = await response.json()
  if (data?.status !== 'ok' || data.service !== 'unilife' || data.api_version !== '1') {
    throw new Error('后端返回了不同版本的接口')
  }
  return { status: data.status, service: data.service, api_version: data.api_version }
}
