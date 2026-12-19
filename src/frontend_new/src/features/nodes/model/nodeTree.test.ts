import { expect, it } from 'vitest'
import { buildTree, collectFolderKeys } from './nodeTree'

function entry(id: string, ...categories: string[]) {
  return { id, title: id, label: id, categories, aliases: [] }
}

it('preserves distinct folder identities across translation and repeated labels', () => {
  const items = [entry('A', 'First', 'Group'), entry('B', 'Second', 'Group')]
  const original = buildTree(items, 'all')
  const translated = buildTree(items, 'all', undefined, () => '分组')
  expect(collectFolderKeys(translated)).toEqual(collectFolderKeys(original))
  expect(translated.children?.map(node => node.label)).toEqual(['分组', '分组'])
  expect(translated.children?.map(node => node.key)).toEqual(['all/First', 'all/Second'])
})

it('sorts folders before leaves recursively without changing registration order', () => {
  const items = [entry('Z', 'Tools'), entry('B', 'Tools', 'Nested'), entry('A', 'Tools'), entry('C', 'Core')]
  const descending = buildTree(items, 'all', 'desc')
  expect(descending.children?.[0].children?.map(node => node.label)).toEqual(['Nested', 'Z', 'A'])
  const sorted = buildTree(items, 'all', 'asc')
  expect(sorted.children?.map(node => node.label)).toEqual(['Core', 'Tools'])
  expect(sorted.children?.[1].children?.map(node => node.label)).toEqual(['Nested', 'A', 'Z'])
  const original = buildTree(items, 'all')
  expect(original.children?.[0].children?.map(node => node.label)).toEqual(['Z', 'Nested', 'A'])
})
