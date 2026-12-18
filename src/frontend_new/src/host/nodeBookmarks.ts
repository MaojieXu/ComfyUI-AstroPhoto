import type { InjectionKey } from 'vue'
import { isRecord } from '@/api/errors'
import type { Host } from './types'

export const bookmarkSetting = 'Comfy.NodeLibrary.Bookmarks.V2'

export function nodeBookmarks(setting: Host['extensionManager']['setting'], events: EventTarget) {
  function read() {
    const value = setting.get(bookmarkSetting)
    if (!Array.isArray(value) || !value.every(entry => typeof entry === 'string')) return null
    return value as string[]
  }

  return {
    read,
    subscribe(sync: () => void) {
      const event = bookmarkSetting + '.change'
      events.addEventListener(event, sync)
      return () => events.removeEventListener(event, sync)
    },
    async toggle(path: string) {
      // Read immediately before writing: ComfyUI owns the entire list, including other extensions.
      const paths = read()
      if (!paths) throw new Error('Cannot update unreadable ComfyUI bookmarks')
      const next = paths.includes(path) ? paths.filter(entry => entry !== path) : [...paths, path]
      // The host may resolve an HTTP failure even though its types declare void.
      const result: unknown = await setting.set(bookmarkSetting, next)
      if (isRecord(result) && result.status === 'refused') throw new Error('Bookmark write refused')
      if (isRecord(result) && result.status === 'indeterminate') throw new UnconfirmedBookmarkWrite()
    },
  }
}

export const nodeBookmarksKey: InjectionKey<ReturnType<typeof nodeBookmarks>> = Symbol('hostNodeBookmarks')

export class UnconfirmedBookmarkWrite extends Error {}
