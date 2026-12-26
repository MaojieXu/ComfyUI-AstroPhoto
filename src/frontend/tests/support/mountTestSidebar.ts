import type { ApiClient } from '@/api/client'
import { createSidebarRuntime, mountSidebar } from '@/features/sidebar/mountSidebar'

type TestSidebarOptions = Omit<Parameters<typeof mountSidebar>[1], 'connection' | 'sync'> & { apiClient: ApiClient }

export function mountTestSidebar(sidebarPanel: HTMLElement, { apiClient, ...sidebarOptions }: TestSidebarOptions) {
  const runtime = createSidebarRuntime(apiClient, sidebarOptions.events)
  return mountSidebar(sidebarPanel, { ...sidebarOptions, ...runtime, onUnmount: () => {
    runtime.sync.dispose()
    sidebarOptions.onUnmount?.()
  } })
}
