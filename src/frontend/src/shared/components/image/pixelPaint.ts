import type { PixelFrame } from '@/contracts/pixelFrame'

const isLittleEndian = new Uint8Array(new Uint32Array([1]).buffer)[0] === 1

/** Expand packed preview bytes only while uploading a strip to the canvas. */
export function paintPixelFrame(canvas: HTMLCanvasElement, { width, height, channels, pixelBytes }: PixelFrame) {
  if (canvas.width !== width) canvas.width = width
  if (canvas.height !== height) canvas.height = height
  const paintContext = canvas.getContext('2d', { alpha: false })
  if (!paintContext) throw new Error('CANVAS_CONTEXT_UNAVAILABLE')
  const strip = paintContext.createImageData(width, Math.min(height, 256))
  const rgba = strip.data
  const packed = new Uint32Array(rgba.buffer, rgba.byteOffset, rgba.length / 4)
  let sourceIndex = 0
  for (let row = 0; row < height; row += strip.height) {
    const pixelCount = Math.min(strip.height, height - row) * width
    for (let pixelIndex = 0; pixelIndex < pixelCount; pixelIndex++) {
      const red = pixelBytes[sourceIndex++]!
      const green = channels === 1 ? red : pixelBytes[sourceIndex++]!
      const blue = channels === 1 ? red : pixelBytes[sourceIndex++]!
      packed[pixelIndex] = isLittleEndian
        ? 0xff000000 | red | (green << 8) | (blue << 16)
        : (red << 24) | (green << 16) | (blue << 8) | 255
    }
    paintContext.putImageData(strip, 0, row)
  }
}
