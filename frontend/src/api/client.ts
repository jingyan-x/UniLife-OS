import { invoke, isTauri } from '@tauri-apps/api/core'

export let API_ORIGIN = ''

export async function initializeBackend(): Promise<void> {
  const configured = isTauri()
    ? await invoke<string>('get_backend_url')
    : import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_ORIGIN || 'http://127.0.0.1:8000'
  API_ORIGIN = configured.replace(/\/+$/, '')
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

export async function check(response: Response) {
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new ApiError(response.status, body?.error?.message || `服务返回 HTTP ${response.status}`)
  }
  return response
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await check(
    await fetch(API_ORIGIN + '/api' + path, { cache: 'no-store', ...options }),
  )
  return response.json()
}
export function json(method: string, body: unknown): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
}
export function explain(error: unknown) {
  return error instanceof TypeError
    ? '连接中断，请检查本机后端后重试。'
    : error instanceof Error
      ? error.message
      : '请求未完成。'
}
