export const specifications = {
  camera: ['sensor_model', 'sensor_color', 'pixel_size_um', 'sensor_width_mm', 'sensor_height_mm', 'resolution_width_px', 'resolution_height_px'],
  primary_optics: ['aperture_mm', 'focal_length_mm'],
  optical_accessory: ['accessory_type', 'magnification', 'back_focus_mm'],
  filter: ['filter_type', 'center_wavelength_nm', 'bandwidth_nm', 'filter_size'],
  other: [],
} as const

export type DeviceKind = keyof typeof specifications
export type Specification = typeof specifications[DeviceKind][number]

export const units = {
  pixel_size_um: 'μm',
  sensor_width_mm: 'mm',
  sensor_height_mm: 'mm',
  resolution_width_px: 'px',
  resolution_height_px: 'px',
  aperture_mm: 'mm',
  focal_length_mm: 'mm',
  magnification: '×',
  back_focus_mm: 'mm',
  center_wavelength_nm: 'nm',
  bandwidth_nm: 'nm',
} satisfies Partial<Record<Specification, string>>

// Stepping affects the buttons only. Typed values retain their own precision.
export const steps = {
  pixel_size_um: 0.01,
  sensor_width_mm: 0.1,
  sensor_height_mm: 0.1,
  resolution_width_px: 1,
  resolution_height_px: 1,
  aperture_mm: 1,
  focal_length_mm: 1,
  magnification: 0.01,
  back_focus_mm: 0.1,
  center_wavelength_nm: 0.1,
  bandwidth_nm: 0.1,
} satisfies Record<keyof typeof units, number>
