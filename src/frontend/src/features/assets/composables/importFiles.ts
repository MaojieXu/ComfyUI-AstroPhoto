const collator = new Intl.Collator(undefined, { numeric: true })
type Direction = 'ascending' | 'descending' | 'reverse'

export function sortImportFiles<T extends { name: string }>(sourceFiles: T[], direction: Direction): T[] {
  const sortedFiles = [...sourceFiles]
  if (direction === 'reverse') return sortedFiles.reverse()
  return sortedFiles.sort((a, b) => collator.compare(a.name, b.name) * (direction === 'ascending' ? 1 : -1))
}

export function moveImportFile<T>(sourceFiles: T[], from: number, delta: number) {
  const to = from + delta
  if (from < 0 || from >= sourceFiles.length || to < 0 || to >= sourceFiles.length) return sourceFiles
  const reorderedFiles = [...sourceFiles]
  reorderedFiles.splice(to, 0, ...reorderedFiles.splice(from, 1))
  return reorderedFiles
}
