import { expect, it } from 'vitest'
import { projects, resolveSamples, samples, sessions } from './resources'
import { folder, reference, searchTree } from './resourceTree'

it('references a single sequence from two projects and a session with independent tree paths', () => {
  const ids = [projects[0].inputs[0], projects[1].inputs[0], sessions[2].assets[0]]
  const refs = resolveSamples(ids).map((item, index) => reference(String(index), item))
  expect(refs.map(row => row.data?.assetId)).toEqual(['ha', 'ha', 'ha'])
  expect(new Set(refs.map(row => row.key)).size).toBe(3)
  expect(new Set(samples.map(item => item.id)).size).toBe(samples.length)
})

it('matches a sequence member with both ancestors without mutating the source', () => {
  const sequence = reference('series', resolveSamples(['ha'])[0], true)
  const root = folder('series', 'Sequences', [sequence])
  const result = searchTree([root], 'Ha_046')
  expect(result.expanded).toEqual(['series/ha', 'series'])
  expect(result.children[0].children?.[0].children).toHaveLength(1)
  expect(sequence.children).toHaveLength(46)
})
