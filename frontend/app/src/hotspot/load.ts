import type { PolygonLikeGeometry } from '../types'
import type {
  HotspotAssets,
  HotspotCell,
  HotspotCluster,
  HotspotScale,
  HotspotSummary,
  HotspotTopItem,
} from './types'

interface FeatureCollection {
  type: 'FeatureCollection'
  features: Array<{
    type: 'Feature'
    properties: Record<string, unknown>
    geometry: PolygonLikeGeometry
  }>
}

interface ClusterFeatureCollection {
  type: 'FeatureCollection'
  features: Array<{
    type: 'Feature'
    properties: Record<string, unknown>
    geometry: PolygonLikeGeometry
  }>
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path, { cache: 'no-store' })
  if (!response.ok) throw new Error(`${path} → HTTP ${response.status}`)
  return (await response.json()) as T
}

function number(value: unknown, fallback = 0): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback
}

function text(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function center(value: unknown, fallback: number): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback
}

/**
 * 后端 GeoJSON（snake_case）→ 页面内部 HotspotCell。
 * 真实格是多边形；mock 仍是矩形，两者都由 geometry/矩形兜底统一消费。
 */
function toCell(feature: FeatureCollection['features'][number]): HotspotCell {
  const p = feature.properties
  const isHotspot = Boolean(p.is_hotspot)
  const cluster = text(p.cluster_name) || (isHotspot ? '热点簇' : '未分类')
  const cellId = text(p.cell_id)
  const placeName = text(p.place_name)
  const roadName = text(p.road_name)
  const name =
    cluster && cluster !== '未分类' && !cluster.startsWith('热点簇')
      ? cluster
      : [placeName, roadName].filter(Boolean).join(' · ') || cellId
  return {
    id: cellId,
    name: name || cellId,
    cluster: text(p.cluster_id) || cluster,
    placeName,
    roadName,
    lng: center(p.center_lng, 0),
    lat: center(p.center_lat, 0),
    geometry: feature.geometry,
    score: number(p.score),
    grade: text(p.grade) || '—',
    rank: number(p.rank),
    percentile: number(p.percentile),
    nSeg: number(p.n_seg),
    lenM: number(p.len_m),
    isHotspot,
    eligible: Boolean(p.eligible),
    zScore: number(p.z_score),
    subs: {
      s_safety: number(p.s_safety),
      s_green: number(p.s_green),
      s_slope: number(p.s_slope),
      s_cross: number(p.s_cross),
      s_fac: number(p.s_fac),
      s_air: number(p.s_air),
    },
  }
}

/** 读取真实热点资产；缺文件由调用方决定是否回退 mock。 */
export async function loadHotspotAssets(scale: HotspotScale): Promise<HotspotAssets> {
  const grid = await getJson<FeatureCollection>(`/geo/hotspot/grid_${scale}m.geojson`)
  if (grid.type !== 'FeatureCollection' || !Array.isArray(grid.features)) {
    throw new Error('热点网格不是 FeatureCollection')
  }
  const cells = grid.features
    .map(toCell)
    .filter((cell) => cell.id && Number.isFinite(cell.score))
    .sort((a, b) => (a.rank || 99999) - (b.rank || 99999) || b.score - a.score)

  const clusterFile = scale === 500 ? 'hotspots.geojson' : `hotspots_${scale}m.geojson`
  const [clusterFc, top, summary] = await Promise.all([
    getJson<ClusterFeatureCollection>(`/geo/hotspot/${clusterFile}`).catch(() => null),
    getJson<HotspotTopItem[]>('/geo/hotspot/top20.json').catch(() => []),
    getJson<HotspotSummary>('/geo/hotspot/summary.json').catch(() => null),
  ])
  const clusters: HotspotCluster[] = (clusterFc?.features ?? []).map((feature) => {
    const p = feature.properties
    return {
      clusterId: text(p.cluster_id),
      name: text(p.cluster_name) || text(p.cluster_id),
      meanScore: number(p.mean_score),
      maxScore: number(p.max_score),
      cellCount: number(p.cell_count),
      lenM: number(p.len_m),
      zMax: number(p.z_max),
      centerLng: center(p.center_lng, 0),
      centerLat: center(p.center_lat, 0),
      geometry: feature.geometry,
    }
  })
  return { cells, top, clusters, summary }
}
