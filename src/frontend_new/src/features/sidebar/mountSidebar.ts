import { createApp } from 'vue'
import { createFrontendI18n, normalizeLocale } from '@/i18n'
import SidebarPreview from './SidebarPreview.vue'

export function mountSidebar(container: HTMLElement, settings: EventTarget, getLocale: () => unknown) {
  const i18n = createFrontendI18n(getLocale())
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  container.classList.add('astrophoto-host-container')
  container.append(root)
  const app = createApp(SidebarPreview).use(i18n)
  app.mount(root)
  const update = (event: Event) => {
    const value = (event as CustomEvent<{ value?: unknown }>).detail?.value
    i18n.global.locale.value = normalizeLocale(value ?? getLocale())
  }
  settings.addEventListener('Comfy.Locale.change', update)
  return () => {
    settings.removeEventListener('Comfy.Locale.change', update)
    app.unmount()
    root.remove()
    container.classList.remove('astrophoto-host-container')
  }
}
