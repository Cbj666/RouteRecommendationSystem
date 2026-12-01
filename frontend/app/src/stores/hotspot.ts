import { computed, reactive } from 'vue'
import { loadHotspotAssets } from '../hotspot/load'
import type {
  HotspotCell,
  HotspotCluster,
  HotspotScale,
  HotspotSummary,
  HotspotTopItem,
} from '../hotspot/types'
import { HOTSPOT_CELLS as MOCK_CELLS, HOTSPOT_SOURCE_NOTE } from '../mocks/hotspot'
import { setOrigin, state } from './planner'

export type HotspotFilter = 'all' | 'hotspot'
export type HotspotStatus = 'idle' | 'loading' | 'ready' | 'empty' | 'mock' | 'error'
export interface HotspotFocusRequest {
  lng: number
  lat: number
  token: number
}

export const hotspotState = reactive({
  cells: [] as HotspotCell[],
  clusters: [] as HotspotCluster[],
  top: [] as HotspotTopItem[],
  summary: null as HotspotSummary | null,
  scale: 1000 as HotspotScale,
  selectedId: '',
  focusRequest: null as HotspotFocusRequest | null,
  filter: 'all' as HotspotFilter,
  roadsVisible: false,
  facilitiesVisible: false,
  metroStopsVisible: false,
  status: 'idle' as HotspotStatus,
  error: '',
  note: HOTSPOT_SOURCE_NOTE,
  source: 'mock' as 'backend' | 'mock',
})

let requestId = 0
let focusToken = 0

function useMock(): void {
  hotspotState.cells = MOCK_CELLS
  hotspotState.clusters = []
  hotspotState.top = []
  hotspotState.summary = null
  hotspotState.status = 'mock'
  hotspotState.source = 'mock'
  hotspotState.error = ''
  hotspotState.note = `${HOTSPOT_SOURCE_NOTE}（未找到后端热点资产，已回退示例）`
  hotspotState.selectedId = MOCK_CELLS[0]?.id ?? ''
  hotspotState.focusRequest = null
}

/** 加载失败时的显式演示入口；不再静默伪装成后端成功。 */
export function loadDemoData(): void {
  useMock()
}

function noteFor(scale: HotspotScale, summary: HotspotSummary | null): string {
  const grid = summary?.grids?.[String(scale)]
  const cells = grid?.cells ?? hotspotState.cells.length
  return `${scale} m 网格 · ${cells.toLocaleString()} 格 · 后端分析结果`
}

/** 读取后端同步资产；失败时回退示例，不让整个热点页白屏。 */
export async function loadHotspots(
  scale: HotspotScale = hotspotState.scale,
  options: { force?: boolean } = {},
): Promise<void> {
  if (!options.force && hotspotState.status === 'ready' && hotspotState.scale === scale) return
  const id = ++requestId
  hotspotState.status = 'loading'
  hotspotState.error = ''
  hotspotState.scale = scale
  try {
    const data = await loadHotspotAssets(scale)
    if (id !== requestId) return
    if (!data.cells.length) {
      hotspotState.cells = []
      hotspotState.clusters = []
      hotspotState.top = data.top
      hotspotState.summary = data.summary
      hotspotState.status = 'empty'
      hotspotState.source = 'backend'
      hotspotState.note = `${scale} m 网格 · 没有可用网格`
      hotspotState.selectedId = ''
      return
    }
    hotspotState.cells = data.cells
    hotspotState.clusters = data.clusters
    hotspotState.top = data.top
    hotspotState.summary = data.summary
    hotspotState.status = 'ready'
    hotspotState.source = 'backend'
    hotspotState.note = noteFor(scale, data.summary)
    hotspotState.focusRequest = null
    const current = data.cells.find((cell) => cell.id === hotspotState.selectedId)
    const firstCell =
      data.cells.find((cell) => cell.rank === 1) ?? data.cells[0]
    hotspotState.selectedId = current?.id ?? firstCell.id
  } catch (error) {
    if (id !== requestId) return
    hotspotState.error = error instanceof Error ? error.message : String(error)
    hotspotState.cells = []
    hotspotState.clusters = []
    hotspotState.top = []
    hotspotState.summary = null
    hotspotState.status = 'error'
    hotspotState.source = 'backend'
    hotspotState.note = '后端热点资产加载失败'
    hotspotState.selectedId = ''
  }
}

export function setHotspotScale(scale: HotspotScale): void {
  if (scale === hotspotState.scale && hotspotState.status === 'ready') return
  void loadHotspots(scale, { force: true })
}

export const filteredHotspots = computed<HotspotCell[]>(() => {
  const list =
    hotspotState.filter === 'hotspot'
      ? hotspotState.cells.filter((cell) => cell.isHotspot)
      : hotspotState.cells
  return [...list].sort(
    (a, b) => (a.rank || 99999) - (b.rank || 99999) || b.score - a.score,
  )
})

export const selectedHotspot = computed<HotspotCell | null>(
  () => hotspotState.cells.find((cell) => cell.id === hotspotState.selectedId) ?? null,
)

export const hotspotCount = computed(
  () => hotspotState.cells.filter((cell) => cell.isHotspot).length,
)

export function selectHotspot(id: string): void {
  if (hotspotState.cells.some((cell) => cell.id === id)) hotspotState.selectedId = id
}

/** 榜单点击：选中并请求地图把该格放到中心；地图点击仍然只选中。 */
export function focusHotspot(id: string): void {
  const cell = hotspotState.cells.find((item) => item.id === id)
  if (!cell) return
  hotspotState.selectedId = id
  hotspotState.focusRequest = {
    lng: cell.lng,
    lat: cell.lat,
    token: ++focusToken,
  }
}

export function setHotspotFilter(filter: HotspotFilter): void {
  hotspotState.filter = filter
  if (!filteredHotspots.value.some((cell) => cell.id === hotspotState.selectedId)) {
    hotspotState.selectedId = filteredHotspots.value[0]?.id ?? ''
  }
}

/** 热点页的底图设施开关；调用现有 planner 图层状态，不新增地图适配逻辑。 */
export function setFacilitiesVisible(visible: boolean): void {
  hotspotState.facilitiesVisible = visible
  if (state.manifest?.layers.some((layer) => layer.id === 'facilities')) {
    state.layersEnabled.facilities = visible
  }
}

export function setRoadsVisible(visible: boolean): void {
  hotspotState.roadsVisible = visible
  if (state.manifest) {
    state.layersEnabled.roads_central = visible
    state.layersEnabled.roads_arterial = visible
    state.layersEnabled.roads_all = false
  }
}

export function setMetroStopsVisible(visible: boolean): void {
  hotspotState.metroStopsVisible = visible
  if (state.manifest?.layers.some((layer) => layer.id === 'metro_stops')) {
    state.layersEnabled.metro_stops = visible
  }
}

/** 只回填起点并跳到环线页，不自动生成路线（与任务书交互约定一致）。 */
export function useHotspotAsOrigin(): void {
  const cell = selectedHotspot.value
  if (!cell) return
  setOrigin(
    {
      name: `${cell.name}（热点网格）`,
      lng: cell.lng,
      lat: cell.lat,
    },
    'preset',
  )
  state.tab = 'loops'
}
