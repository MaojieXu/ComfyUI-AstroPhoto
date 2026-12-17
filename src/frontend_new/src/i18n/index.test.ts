import { describe, expect, it } from 'vitest'
import { normalizeLocale } from './index'

describe('normalizeLocale', () => {
  it('accepts Chinese variants and falls back to English for unsupported locales', () => {
    expect(['zh', 'zh-CN', 'ZH_TW', 'fr', undefined].map(normalizeLocale))
      .toEqual(['zh', 'zh', 'zh', 'en', 'en'])
  })
})
