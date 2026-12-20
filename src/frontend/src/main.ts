import './styles/index.css'
import { createApiClient } from './api/client'
import { comfyTransport } from './host/comfyApi'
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
  const transport = comfyTransport(host.api)
  // The runtime does not expose a frontend diagnostics endpoint.
  const client = createApiClient(transport)
  registerExtension(host, client)
}
