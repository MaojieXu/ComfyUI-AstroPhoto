import { expect, it, vi } from 'vitest'
import { bookmarkSetting, nodeBookmarks } from './nodeBookmarks'

it('changes only the exact path in the latest host bookmark list', async () => {
  let paths = ['Other', 'A', 'Folder/', 'Folder/A', 'Folder/B']
  const setting = {
    get: <T,>() => paths as T,
    set: vi.fn((key: string, value: unknown) => {
      expect(key).toBe(bookmarkSetting)
      paths = value as string[]
    }),
  }
  const bookmarks = nodeBookmarks(setting, new EventTarget())
  await bookmarks.toggle('Folder/A')
  expect(paths).toEqual(['Other', 'A', 'Folder/', 'Folder/B'])
  paths.push('External')
  await bookmarks.toggle('A')
  expect(paths).toEqual(['Other', 'Folder/', 'Folder/B', 'External'])
  await bookmarks.toggle('A')
  expect(paths.at(-1)).toBe('A')
})

it('does not overwrite an unreadable host setting', async () => {
  const set = vi.fn()
  const bookmarks = nodeBookmarks({ get: () => undefined, set }, new EventTarget())
  await expect(bookmarks.toggle('A')).rejects.toThrow()
  expect(set).not.toHaveBeenCalled()
})

it('releases the host change listener on unsubscribe', () => {
  const events = new EventTarget()
  const bookmarks = nodeBookmarks({ get: vi.fn(), set: vi.fn() }, events)
  const listener = vi.fn()
  const stop = bookmarks.subscribe(listener)
  events.dispatchEvent(new Event(bookmarkSetting + '.change'))
  stop()
  events.dispatchEvent(new Event(bookmarkSetting + '.change'))
  expect(listener).toHaveBeenCalledOnce()
})
