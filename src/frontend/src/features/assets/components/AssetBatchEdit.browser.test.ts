import { mountWithTooltips } from '../../../../tests/support/mountWithTooltips'
import { expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { ApiError } from '@/api/errors'
import { createFrontendI18n } from '@/i18n'
import type { Owner, Sync } from '../model/types'
import AssetBatchEdit from './AssetBatchEdit.vue'
import '@/styles/index.css'

it('skips unchanged items, continues after conflicts and writes only classification', async () => {
  const target = { instanceId: 'local' }
  const json = vi.fn().mockRejectedValueOnce(new ApiError({ kind: 'http', code: 'REVISION_CONFLICT', status: 409 }))
    .mockResolvedValueOnce({})
  const invalidateScope = vi.fn()
  const wrapper = mountWithTooltips(AssetBatchEdit, {
    attachTo: document.body,
    props: {
      owner: { availableStorageTarget: () => target, client: { json } } as unknown as Owner,
      sync: { invalidateScope } as unknown as Sync,
    },
    global: { plugins: [createFrontendI18n('en')], stubs: { AssetPicker: true } },
  })
  try {
    const row = { id: 1, name: 'Dark', media_type: 'image', role: 'capture', frame_type: 'dark', row_version: 4 }
    wrapper.getComponent({ name: 'AssetPicker' }).vm.$emit('select', [
      row, { ...row, id: 2, name: 'Changed', frame_type: 'flat' }, { ...row, id: 3, media_type: 'sequence', frame_type: 'light' },
    ])
    await page.getByRole('button', { name: 'Help for Frame type' }).click()
    await expect.element(page.getByTestId('tooltip-text')).toHaveTextContent('Classify frames by capture type, such as light, dark, flat, bias or dark flat.')
    expect(json).not.toHaveBeenCalled()
    await page.getByRole('combobox', { name: 'Frame type' }).click()
    await page.getByRole('option', { name: 'Dark', exact: true }).click()
    await page.getByRole('button', { name: 'Confirm changes' }).click()
    await expect.element(page.getByRole('status')).toHaveTextContent('Updated 1, skipped 1, unresolved 1.')
    expect(json.mock.calls.map(call => call[0])).toEqual(['/assets/2', '/assets/3'])
    expect(json.mock.calls[1][1].body).toEqual({ expected_version: 4, role: 'capture', frame_type: 'dark' })
    expect(wrapper.text()).toContain('Changed')
    expect(invalidateScope).toHaveBeenCalledWith('library')
  } finally {
    wrapper.unmount()
  }
})
