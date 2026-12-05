import type { Kind } from '../../equipment/api';

export const deviceSpecificationFields = {
  camera: ['sensor_model', 'pixel_size_um', 'sensor_width_mm', 'sensor_height_mm', 'resolution_width_px', 'resolution_height_px', 'sensor_color'],
  primary_optics: ['aperture_mm', 'focal_length_mm'],
  optical_accessory: ['accessory_type', 'magnification', 'back_focus_mm'],
  filter: ['filter_type', 'center_wavelength_nm', 'bandwidth_nm', 'filter_size'],
  other: [],
} as const satisfies Record<Kind, readonly string[]>;

export const numericSpecifications = new Set<string>([
  'pixel_size_um', 'sensor_width_mm', 'sensor_height_mm', 'resolution_width_px', 'resolution_height_px',
  'aperture_mm', 'focal_length_mm', 'magnification', 'back_focus_mm', 'center_wavelength_nm', 'bandwidth_nm',
]);
