/** HTTP-клиент к нашему API: cookie-сессия и CSRF-токен из cookie в заголовок. */

const BASE = '/api/v1'
const CSRF_COOKIE = 'ah_csrf'
const CSRF_HEADER = 'X-CSRF-Token'

export class ApiError extends Error {
  status: number
  code: string
  fields: Record<string, string>
  payload: Record<string, unknown>

  constructor(status: number, code: string, message: string, payload: Record<string, unknown> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = (payload.fields as Record<string, string>) ?? {}
    this.payload = payload
  }
}

function readCookie(name: string): string {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`))
  return match ? decodeURIComponent(match[1]) : ''
}

let csrfPrimed = false

async function primeCsrf(force = false): Promise<void> {
  // Cookie не разделяются по портам, поэтому в браузере легко остаётся токен
  // от другой сессии на том же хосте. force используется, когда сервер такой
  // токен отверг: иначе вход был бы заблокирован до ручной чистки cookie.
  if (!force && (csrfPrimed || readCookie(CSRF_COOKIE))) {
    csrfPrimed = true
    return
  }
  await fetch(`${BASE}/auth/csrf`, { credentials: 'include', cache: 'no-store' })
  csrfPrimed = true
}

/** Сбрасывается после входа и выхода: токен привязан к сессии и меняется вместе с ней. */
export function resetCsrf(): void {
  csrfPrimed = false
}

export interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown
  query?: Record<string, unknown>
  /** keepalive нужен для сохранения позиции просмотра при закрытии вкладки */
  keepalive?: boolean
}

function buildUrl(path: string, query?: Record<string, unknown>): string {
  const url = `${BASE}${path}`
  if (!query) return url
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === '') continue
    if (Array.isArray(value)) {
      if (value.length) params.set(key, value.join(','))
    } else {
      params.set(key, String(value))
    }
  }
  const qs = params.toString()
  return qs ? `${url}?${qs}` : url
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  try {
    return await sendRequest<T>(path, options)
  } catch (error) {
    // устаревший токен — обновляем его и повторяем ровно один раз
    if (error instanceof ApiError && error.code === 'csrf_token') {
      await primeCsrf(true)
      return await sendRequest<T>(path, options)
    }
    throw error
  }
}

async function sendRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = (options.method ?? 'GET').toUpperCase()
  const unsafe = !['GET', 'HEAD', 'OPTIONS'].includes(method)

  if (unsafe) await primeCsrf()

  const headers = new Headers(options.headers)
  if (options.body !== undefined) headers.set('Content-Type', 'application/json')
  if (unsafe) headers.set(CSRF_HEADER, readCookie(CSRF_COOKIE))

  const response = await fetch(buildUrl(path, options.query), {
    ...options,
    method,
    headers,
    credentials: 'include',
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  })

  if (response.status === 204) return undefined as T

  const isJson = (response.headers.get('content-type') ?? '').includes('json')
  const payload = isJson ? await response.json() : await response.text()

  if (!response.ok) {
    const data = (typeof payload === 'object' && payload ? payload : {}) as Record<string, unknown>
    throw new ApiError(
      response.status,
      (data.code as string) ?? 'http_error',
      (data.detail as string) ?? `Ошибка ${response.status}`,
      data,
    )
  }

  return payload as T
}

export const api = {
  get: <T>(path: string, query?: Record<string, unknown>) => apiFetch<T>(path, { query }),
  post: <T>(path: string, body?: unknown, query?: Record<string, unknown>) =>
    apiFetch<T>(path, { method: 'POST', body, query }),
  put: <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: 'PUT', body }),
  patch: <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: 'PATCH', body }),
  delete: <T>(path: string) => apiFetch<T>(path, { method: 'DELETE' }),
}
