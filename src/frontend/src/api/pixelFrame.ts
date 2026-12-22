import type { PixelFrame } from '@/contracts/pixelFrame'

export function readPixelFrame({ buffer, headers }: { buffer: ArrayBuffer; headers: Headers }, node16 = false): PixelFrame {
  const width = Number(headers.get('X-AstroPhoto-Width'))
  const height = Number(headers.get('X-AstroPhoto-Height'))
  const channels = Number(headers.get('X-AstroPhoto-Channels'))
  if (node16 && headers.get('X-AstroPhoto-Pixel-Format') !== 'uint16le')
    throw new TypeError('Expected 16-bit node pixels')
  if (headers.get('Content-Type')?.split(';')[0]?.trim() !== 'application/octet-stream'
    || !Number.isSafeInteger(width) || width < 1 || !Number.isSafeInteger(height) || height < 1
    || (channels !== 1 && channels !== 3) || buffer.byteLength !== width * height * channels * (node16 ? 2 : 1))
    throw new TypeError('Invalid preview pixels')
  return { width, height, channels, data: node16 ? new Uint16Array(buffer) : new Uint8Array(buffer) }
}
