export type Transport = (route: string, init: RequestInit) => Promise<Response>

export interface RequestOptions {
  signal?: AbortSignal
  timeoutMs?: number | null
  cache?: RequestCache
  background?: 'tasks'
}

export type JsonOptions = RequestOptions & (
  | { method?: 'GET'; body?: never }
  | { method: 'POST' | 'PUT' | 'PATCH' | 'DELETE'; body?: object }
)

export type Parser<T> = (value: unknown) => T | Promise<T>
