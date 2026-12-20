import { computed, shallowRef } from 'vue'

const collator = new Intl.Collator(undefined, { numeric: true })
type Direction = 'ascending' | 'descending' | 'reverse'

export function sortedFiles<T extends { name: string }>(items: T[], direction: Direction): T[] {
  const next = [...items]
  if (direction === 'reverse') return next.reverse()
  return next.sort((a, b) => collator.compare(a.name, b.name) * (direction === 'ascending' ? 1 : -1))
}

export function movedFiles<T>(items: T[], from: number, delta: number) {
  const to = from + delta
  if (from < 0 || from >= items.length || to < 0 || to >= items.length) return items
  const next = [...items]
  next.splice(to, 0, ...next.splice(from, 1))
  return next
}

function hint(file: File) {
  return JSON.stringify([file.name, file.size, file.lastModified, file.webkitRelativePath])
}

export function useImportFiles() {
  const files = shallowRef<File[]>([])
  const skipped = shallowRef<File[]>([])
  const duplicateCount = computed(() => skipped.value.length)

  function addFiles(selection: FileList | File[], replace = false) {
    if (!selection.length) return
    const next = replace ? [] : [...files.value]
    const seen = new Set(next.map(hint))
    const duplicates = replace ? [] : [...skipped.value]
    const batch = [...selection].sort((a, b) =>
      collator.compare(a.webkitRelativePath || a.name, b.webkitRelativePath || b.name))
    for (const file of batch) {
      const key = hint(file)
      if (seen.has(key)) duplicates.push(file)
      else {
        next.push(file)
        seen.add(key)
      }
    }
    if (replace || next.length !== files.value.length) files.value = next
    skipped.value = duplicates
  }

  function resolveDuplicates(keep: boolean) {
    if (keep) files.value = [...files.value, ...skipped.value]
    skipped.value = []
  }

  function clearFiles() {
    files.value = []
    skipped.value = []
  }

  return { files, duplicateCount, addFiles, resolveDuplicates, clearFiles }
}
