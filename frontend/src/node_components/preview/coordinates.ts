export type ImageSize = { width: number; height: number };
export type Point = { x: number; y: number };
export type Rectangle = Point & ImageSize;

export function imagePosition(event: Pick<PointerEvent, 'clientX' | 'clientY'>, bounds: DOMRect,
  image: ImageSize, edge = false): Point {
  const pixel = (offset: number, size: number, length: number) => {
    const position = offset * length / size;
    return Math.max(0, Math.min(edge ? length : length - 1, edge ? Math.round(position) : Math.floor(position)));
  };
  return { x: pixel(event.clientX - bounds.left, bounds.width, image.width),
    y: pixel(event.clientY - bounds.top, bounds.height, image.height) };
}
