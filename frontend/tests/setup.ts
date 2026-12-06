import { afterEach, beforeEach, vi } from 'vitest'
import { enableAutoUnmount } from '@vue/test-utils'
import { app, settings, tabs } from './host'
import { stopTaskTracking } from '../src/features/tasks/taskState'

beforeEach(() => {
  vi.clearAllMocks()
  settings.clear()
  settings.set('Comfy.Locale', 'en')
  vi.stubGlobal('app', app)
  Object.assign(app.extensionManager, { toast: {
    success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn(), loading: vi.fn(),
    dismiss: vi.fn(), dismissAll: vi.fn(), add: vi.fn(), addAlert: vi.fn(),
  } })
  app.api.fetchApi.mockImplementation(async () => new Response(JSON.stringify({ name: 'drawing.png', subfolder: 'threed', type: 'temp' })))
})
afterEach(() => {
  stopTaskTracking()
  for (const tab of tabs.splice(0)) tab.destroy?.()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  document.body.replaceChildren()
})
enableAutoUnmount(afterEach)
