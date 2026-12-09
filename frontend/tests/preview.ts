/** Build the binary preview response the node widget handlers return. */
export function pngResponse(size: { width: number; height: number }, declared = size, channels = 1) {
  const canvas = document.createElement('canvas');
  canvas.width = size.width;
  canvas.height = size.height;
  const base64 = canvas.toDataURL().split(',')[1];
  const bytes = Uint8Array.from(atob(base64), character => character.charCodeAt(0));
  return new Response(bytes, {
    headers: {
      'Content-Type': 'image/png',
      'X-Preview-Width': String(declared.width),
      'X-Preview-Height': String(declared.height),
      'X-Preview-Channels': String(channels),
      'X-Preview-Bitpix': '-32',
    },
  });
}
