import type { MessageKey } from '../i18n'

export class ApiError extends Error {
  constructor(
    public readonly code: string,
    public readonly status: number,
    public readonly params: Record<string, unknown> = {},
  ) {
    super(code)
  }

  /** Key of the screen's translated message for this error (falls back to a generic one). */
  get messageKey(): MessageKey {
    const key = `error.${this.code}` as MessageKey
    return this.code === 'network' ? 'error.network' : key
  }
}

export async function apiResponse(path: string, init?: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`/api/v1${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init?.headers },
    })
  } catch {
    throw new ApiError('network', 0)
  }
  if (!response.ok) {
    let code = 'internal_error'
    let params: Record<string, unknown> = {}
    try {
      const body = (await response.json()) as { error?: { code?: string; params?: Record<string, unknown> } }
      code = body.error?.code ?? code
      params = body.error?.params ?? params
    } catch {
      /* not JSON */
    }
    throw new ApiError(code, response.status, params)
  }
  return response
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  return (await (await apiResponse(path, init)).json()) as T
}
