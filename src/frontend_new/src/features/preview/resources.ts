// One read-only fixture for the resource browsers. IDs are shared across views.
export type Media = 'sequence' | 'image' | 'video'
export interface Sample {
  id: string
  name: string
  media: Media
  filter?: string
  frames?: number
  calibration?: 'Dark' | 'Flat' | 'Bias' | 'Dark Flat'
  camera?: string
}

export const samples: Sample[] = [
  { id: 'ha', name: 'NGC 7000 Ha', media: 'sequence', filter: 'Ha', frames: 46 },
  { id: 'oiii', name: 'NGC 7000 OIII', media: 'sequence', filter: 'OIII', frames: 38 },
  { id: 'sii', name: 'NGC 7000 SII', media: 'sequence', filter: 'SII', frames: 52 },
  { id: 'm31', name: 'M 31 RGB', media: 'sequence', filter: 'RGB', frames: 24 },
  { id: 'jupiter', name: 'Jupiter_001.ser', media: 'video' },
  { id: 'red', name: 'NGC7000_R.fit', media: 'image', filter: 'R' },
  { id: 'green', name: 'NGC7000_G.fit', media: 'image', filter: 'G' },
  { id: 'blue', name: 'NGC7000_B.fit', media: 'image', filter: 'B' },
  { id: 'rgb', name: 'NGC7000_RGB.tif', media: 'image', filter: 'RGB' },
]
export const purposes = ['Dark', 'Flat', 'Bias', 'Dark Flat'] as const
for (const calibration of purposes) {
  const camera = calibration === 'Bias' ? 'ASI6200MC' : 'ASI2600MM'
  const filter = calibration === 'Flat' ? 'Ha' : undefined
  const suffix = calibration === 'Dark' ? '300s' : calibration === 'Flat' ? 'Ha' : calibration === 'Bias' ? '0.01s' : '2s'
  const name = calibration.replace(' ', '') + '_' + suffix
  samples.push(
    { id: name, name, calibration, camera, filter, media: 'sequence', frames: 30 },
    { id: 'master-' + name, name: 'Master' + name + '.fit', calibration, camera, filter, media: 'image' },
  )
}

export const sessions = [
  { id: 'night3', date: '2026-10-03', target: 'NGC 7000', assets: ['sii'] },
  { id: 'night2', date: '2026-10-02', target: 'M 31', assets: ['m31'] },
  { id: 'night1', date: '2026-10-01', target: 'NGC 7000', assets: ['ha', 'oiii'] },
  { id: 'planet', date: '2026-09-26', target: 'Jupiter', assets: ['jupiter'] },
]

export const projects = [
  { id: 'sho', name: 'NGC 7000 SHO', inputs: ['ha', 'oiii', 'sii'], results: ['rgb'] },
  { id: 'hoo', name: 'NGC 7000 HOO', inputs: ['ha', 'oiii'], results: [] },
  { id: 'm31', name: 'M 31', inputs: ['m31'], results: [] },
]
const byId = new Map(samples.map(sample => [sample.id, sample]))
export const resolveSamples = (ids: string[]) => ids.map(id => byId.get(id)!)
