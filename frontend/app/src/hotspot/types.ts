import type { PolygonLikeGeometry } from '../types'

export type HotspotScale = 500 | 1000

export interface HotspotSubScores {
  s_safety: number
  s_green: number
  s_slope: number
  s_cross: number
  s_fac: number
  s_air: number
}

/** 页面内部统一使用这一结构；既兼容真实多边形，也兼容 mock 矩形。 */
export interface HotspotCell {
  id: string
  name: string
  cluster: string
  placeName?: string
  roadName?: string
  lng: number
  lat: number
  widthLng?: number
  heightLat?: number
  geometry?: PolygonLikeGeometry
  score: number
  grade: string
  rank: number
  percentile?: number
  nSeg: number
  lenM: number
  isHotspot: boolean
  subs: HotspotSubScores
  zScore?: number
  eligible?: boolean
}

export interface HotspotTopItem {
  cell_id: string
  score: number
  grade: string
  rank: number
  n_seg: number
  len_m: number
  cluster_name?: string | null
  place_name?: string | null
  road_name?: string | null
  percentile?: number
  is_hotspot?: boolean
  center_lng?: number
  center_lat?: number
}

export interface HotspotCluster {
  clusterId: string
  name: string
  meanScore: number
  maxScore: number
  cellCount: number
  lenM: number
  zMax: number
  centerLng: number
  centerLat: number
  geometry: PolygonLikeGeometry
}

export interface HotspotSummary {
  generated_at?: string
  reference_grid_m?: number
  grids?: Record<string, { cells?: number; eligible_cells?: number; hotspot_cells?: number | null }>
  clusters?: number
  validation?: Record<string, unknown>
  warnings?: string[]
  [key: string]: unknown
}

export interface HotspotAssets {
  cells: HotspotCell[]
  top: HotspotTopItem[]
  clusters: HotspotCluster[]
  summary: HotspotSummary | null
}
