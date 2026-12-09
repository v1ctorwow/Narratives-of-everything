const API_BASE = '/api/v1'

export class ApiError extends Error {
  code: number
  constructor(code: number, message: string) {
    super(message)
    this.code = code
  }
}

export function getToken(): string {
  return localStorage.getItem('narratives_token') || ''
}

export function setToken(token: string): void {
  localStorage.setItem('narratives_token', token)
}

export function clearToken(): void {
  localStorage.removeItem('narratives_token')
}

export async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const isFormData = options.body instanceof FormData
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  }
  if (!isFormData) headers['Content-Type'] = 'application/json'
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`

  const response = await fetch(`${API_BASE}${path}`, { ...options, headers })
  const body = await response.json().catch(() => null)
  if (body && body.code !== 0) {
    if (body.code === 10001 || body.code === 10002) {
      clearToken()
    }
    throw new ApiError(body.code, body.message)
  }
  if (!response.ok) {
    throw new ApiError(response.status, '请求失败')
  }
  return body.data as T
}

export async function downloadFile(path: string, filename: string): Promise<void> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const response = await fetch(`${API_BASE}${path}`, { headers })
  if (!response.ok) {
    throw new ApiError(response.status, '下载失败')
  }
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}
