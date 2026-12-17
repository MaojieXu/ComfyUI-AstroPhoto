import './styles/index.css'
import { createApiClient } from './api/client'
import { ApiError } from './api/errors'
import { comfyTransport } from './host/comfyApi'
import { createFailureReporter } from './features/diagnostics/services/frontendErrorReporter'
import { fetchStatus } from './features/status/services/statusService'
import { registerExtension } from './app/registerExtension'
import type { Host } from './host/types'

export function initializeFrontend(host: Host, css: URL) {
  if (!Array.from(document.querySelectorAll<HTMLLinkElement>('link[rel="stylesheet"]'))
    .some(link => link.href === css.href)) {
    const link = document.createElement('link')
    link.rel = 'stylesheet'
    link.href = css.href
    document.head.appendChild(link)
  }
  registerExtension(host)
  const transport = comfyTransport(host.api)
  const client = createApiClient(transport, createFailureReporter(transport))
  void fetchStatus(client).then(status => {
    if (status === 'degraded') console.warn('AstroPhoto reported degraded status')
  }).catch(error => {
    console.error('AstroPhoto status check failed', error instanceof ApiError
      ? { code: error.code, status: error.status, requestId: error.requestId }
      : 'Unexpected error')
  })
}
