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
  expect(frame.data.buffer).toBe(buffer)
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

it('requires a labeled 16-bit node response with two bytes per channel', () => {
  const headers = new Headers(metadata)
  const buffer = new ArrayBuffer(18)
  expect(() => readPixelFrame({ headers, buffer }, true)).toThrow(TypeError)
  headers.set('X-AstroPhoto-Pixel-Format', 'uint16le')
  expect(() => readPixelFrame({ headers, buffer: new ArrayBuffer(9) }, true)).toThrow(TypeError)
  new DataView(buffer).setUint16(0, 0x1234, true)
  const frame = readPixelFrame({ headers, buffer }, true)
  expect(frame.data[0]).toBe(0x1234)
  expect(frame.data.buffer).toBe(buffer)
})
