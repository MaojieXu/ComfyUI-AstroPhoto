export type Transport = (route: string, init: RequestInit) => Promise<Response>

export type RequestTarget =
  | { readonly scope: 'runtime'; readonly runtimeId: string }
  | { readonly scope: 'storage'; readonly runtimeId: string; readonly instanceId: string }

export interface RequestGuard {
  check(method: string, path: string, target?: RequestTarget): void
  rejected(target: RequestTarget, code: string): void
}

export interface RequestOptions {
  target?: RequestTarget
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
