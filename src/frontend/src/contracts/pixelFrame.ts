export type PixelFrame = {
  width: number
  height: number
  channels: 1 | 3
  data: Uint8Array | Uint16Array
}
