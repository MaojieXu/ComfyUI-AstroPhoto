/** Shared cursor response for asset, file, reference and provenance queries. */
export interface AssetPageResponse<T> {
  items: T[]
  total: number
  next_cursor: string | null
}

export interface AssetDetailPageResponse<T> extends AssetPageResponse<T> {
  asset_id: number
}

export interface AssetFileResponse {
  file_id: number
  position: number
  name: string
  stored_filename: string
  file_format: string
  size_bytes: number
  read_state: 'unchecked' | 'readable' | 'partial' | 'missing' | 'unavailable' | 'changed'
  media_properties: {
    width: number | null
    height: number | null
    channels: number | null
    bit_depth: number | null
    pixel_representation: string | null
    sample_type: string | null
  }
  conversion: { source_format: string; conversion_method: string; decoder_name: string | null; decoder_version: string | null }
  excluded?: boolean
}
