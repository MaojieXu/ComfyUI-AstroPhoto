import type { PixelFrame } from '@/contracts/pixelFrame'

export function readPixelFrame({ buffer, headers }: { buffer: ArrayBuffer; headers: Headers }): PixelFrame {
  const width = Number(headers.get('X-AstroPhoto-Width'))
  const height = Number(headers.get('X-AstroPhoto-Height'))
  const channels = Number(headers.get('X-AstroPhoto-Channels'))
  const format = headers.get('X-AstroPhoto-Pixel-Format')
  if (format !== null && format !== 'uint8') throw new TypeError('Expected byte pixels')
  if (headers.get('Content-Type')?.split(';')[0]?.trim() !== 'application/octet-stream'
    || !Number.isSafeInteger(width) || width < 1 || !Number.isSafeInteger(height) || height < 1
    || (channels !== 1 && channels !== 3) || buffer.byteLength !== width * height * channels)
    throw new TypeError('Invalid preview pixels')
  return { width, height, channels, pixelBytes: new Uint8Array(buffer) }
}
