export const kinds = ['camera', 'primary_optics', 'optical_accessory', 'filter', 'other'] as const
export const patterns = ['Mono', 'RGGB', 'BGGR', 'GRBG', 'GBRG', 'X-Trans', 'other'] as const
export type DeviceKind = typeof kinds[number]
export type Pattern = typeof patterns[number]
export const limits = { name: 128, product_name: 256, notes: 2000 } as const
