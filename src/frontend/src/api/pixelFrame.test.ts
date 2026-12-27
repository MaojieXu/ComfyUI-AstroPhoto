import { expect, it } from 'vitest'
import { readPixelFrame } from './pixelFrame'

const metadata = {
  'Content-Type': 'application/octet-stream',
  'X-AstroPhoto-Width': '3',
  'X-AstroPhoto-Height': '1',
  'X-AstroPhoto-Channels': '3',
}

it('reads packed RGB without copying the response body', () => {
  const buffer = new ArrayBuffer(9)
  const frame = readPixelFrame({ buffer, headers: new Headers(metadata) })
  expect(frame.pixelBytes.buffer).toBe(buffer)
  expect([frame.width, frame.height, frame.channels]).toEqual([3, 1, 3])
})

it.each([
  ['Content-Type', 'image/png', 9],
  ['X-AstroPhoto-Width', '0', 0],
  ['X-AstroPhoto-Height', '1.5', 9],
  ['X-AstroPhoto-Channels', '2', 6],
  ['X-AstroPhoto-Channels', '', 0],
  ['X-AstroPhoto-Channels', '3', 8],
  ['X-AstroPhoto-Channels', '1', 4],
] as const)('rejects %s=%s with %i bytes', (name, value, length) => {
  const headers = new Headers({ ...metadata, [name]: value })
  expect(() => readPixelFrame({ headers, buffer: new ArrayBuffer(length) })).toThrow(TypeError)
})

it('rejects high-precision frames even if their dimensions appear valid', () => {
  const headers = new Headers(metadata)
  for (const format of ['uint16le', 'float32']) {
    headers.set('X-AstroPhoto-Pixel-Format', format)
    expect(() => readPixelFrame({ headers, buffer: new ArrayBuffer(9) })).toThrow(TypeError)
  }
})
