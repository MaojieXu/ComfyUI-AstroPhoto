import { expect, it } from 'vitest'
import { camera, setup } from '../../../../tests/support/equipmentFixtures'
import { coreChanged, setupChanges, setupDraft, setupInput, validateMembers } from './equipmentSetupChanges'

it('compares accessories in order, filters and auxiliary equipment as sets', () => {
  const input = { ...setupInput(setupDraft(setup)), optical_accessory_ids: [2, 3], filter_ids: [4, 5], other_ids: [6, 7] }
  const next = { ...input, filter_ids: [5, 4], other_ids: [7, 6] }
  expect(setupChanges(next, input)).toEqual({})
  const changes = setupChanges({ ...next, optical_accessory_ids: [3, 2] }, input)
  expect(changes).toEqual({ optical_accessory_ids: [3, 2] })
  expect(coreChanged(changes)).toBe(true)
  expect(coreChanged({ primary_optics_id: null })).toBe(true)
  expect(coreChanged({ filter_ids: [], other_ids: [] })).toBe(false)
})

it('requires one camera, rejects duplicates and allows retained inactive members only on the original', () => {
  const inactive = { ...camera, status: 'inactive' as const }
  expect(validateMembers([])).toEqual({ camera: 'fieldRequired' })
  expect(validateMembers([camera, camera])).toEqual({ camera: 'duplicateMember' })
  expect(validateMembers([inactive], setup)).toEqual({})
  expect(validateMembers([inactive])).toEqual({ camera: 'inactiveMember' })
  expect(validateMembers([{ ...inactive, id: 8 }], setup)).toEqual({ camera: 'inactiveMember' })
})
