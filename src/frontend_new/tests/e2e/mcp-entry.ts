import { app } from 'comfy:app'
import { createApp, h, onUnmounted } from 'vue'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import McpConnectionPopover from '@/features/mcp/components/McpConnectionPopover.vue'
import SidebarLayout from '@/features/sidebar/SidebarLayout.vue'
import { comfyTransport } from '@/host/comfyApi'
import { createFrontendI18n, normalizeLocale } from '@/i18n'
import '@/styles/index.css'
import ProbePanel from './ProbePanel.vue'

const css = document.createElement('link')
css.rel = 'stylesheet'
css.href = new URL(/* @vite-ignore */ './assets/main.css', import.meta.url).href
document.head.append(css)

app.registerExtension({
  name: 'AstroPhoto.IsolatedConnection',
  setup() {
    const manager = app.extensionManager
    let panel: ReturnType<typeof createApp> | undefined
    manager.registerSidebarTab({
      id: 'astrophoto.isolated.connection',
      type: 'custom',
      title: 'AstroPhoto',
      tooltip: 'AstroPhoto',
      icon: 'pi pi-globe',
      render(container) {
        panel?.unmount()
        const locale = () => manager.setting.get('Comfy.Locale') || navigator.language
        const i18n = createFrontendI18n(locale())
        panel = createApp({
          setup() {
            const owner = useRuntimeStatus(comfyTransport(app.api), ['GET /test/probe', 'PATCH /test/probe'])
            const sync = useRuntimeSync(app.api, owner)
            const update = () => { i18n.global.locale.value = normalizeLocale(locale()) }
            app.ui.settings.addEventListener('Comfy.Locale.change', update)
            onUnmounted(() => {
              app.ui.settings.removeEventListener('Comfy.Locale.change', update)
              sync.dispose()
            })
            sync.checkIdentity()
            return () => h(SidebarLayout, { title: i18n.global.t('title') }, {
              actions: () => h(McpConnectionPopover, { owner, events: app.api }),
              default: () => h(ProbePanel, { owner, sync }),
            })
          },
        }).use(i18n)
        container.classList.add('astrophoto-ui')
        panel.mount(container)
      },
      destroy() {
        panel?.unmount()
        panel = undefined
      },
    })
  },
})
