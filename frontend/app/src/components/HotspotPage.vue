<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { pointInCell } from '../hotspot/geometry'
import { unproject } from '../lib/projection'
import HotspotDetails from './HotspotDetails.vue'
import HotspotLegend from './HotspotLegend.vue'
import HotspotOverlay from './HotspotOverlay.vue'
import HotspotRanking from './HotspotRanking.vue'
import MapStage from './MapStage.vue'
import FooterBar from './FooterBar.vue'
import StatusOverlay from './StatusOverlay.vue'
import {
  filteredHotspots,
  hotspotCount,
  hotspotState,
  loadDemoData,
  loadHotspots,
  selectHotspot,
  setFacilitiesVisible,
  setMetroStopsVisible,
  setRoadsVisible,
} from '../stores/hotspot'
import { currentView, setExtent, state } from '../stores/planner'

const root = ref<HTMLElement | null>(null)
const pixelBox = ref('0 0 1600 1000')
const isMobile = ref(
  typeof window !== 'undefined' &&
    window.matchMedia('(max-width: 1100px), (max-height: 680px)').matches,
)
const drawer = ref<'rank' | 'detail' | null>(null)
const topHotspots = computed(() =>
  [...hotspotState.cells]
    .filter((cell) => cell.rank > 0)
    .sort((a, b) => a.rank - b.rank)
    .slice(0, 20),
)
let frame: HTMLElement | null = null
let svg: SVGSVGElement | null = null
let observer: MutationObserver | null = null
let priorExtent: 'central' | 'city' = 'central'
let priorLayers: Record<string, boolean | undefined> | null = null
let media: MediaQueryList | null = null

function syncMobile(event?: MediaQueryListEvent): void {
  isMobile.value = event ? event.matches : !!media?.matches
  if (!isMobile.value) drawer.value = null
}

function toggleDrawer(next: 'rank' | 'detail'): void {
  drawer.value = drawer.value === next ? null : next
}

function retry(): void {
  void loadHotspots(hotspotState.scale, { force: true })
}

function syncPixelBox(): void {
  if (svg) pixelBox.value = svg.getAttribute('viewBox') || '0 0 1600 1000'
}

function onMapClick(event: MouseEvent): void {
  const target = event.target as HTMLElement | null
  if (target?.closest('.map-controls')) return
  if (!frame || !svg) return

  // 热点页自己消费地图点击，避免 MapStage 把它当成“查询路段”。
  event.stopPropagation()
  event.preventDefault()

  const rect = svg.getBoundingClientRect()
  if (!rect.width || !rect.height) return
  const vb = svg.viewBox.baseVal
  const x = vb.x + ((event.clientX - rect.left) / rect.width) * vb.width
  const y = vb.y + ((event.clientY - rect.top) / rect.height) * vb.height
  const [lng, lat] = unproject(currentView.value, x, y)

  const hit = [...filteredHotspots.value].reverse().find((cell) => pointInCell(lng, lat, cell))
  if (hit) selectHotspot(hit.id)
}

onMounted(() => {
  media = window.matchMedia('(max-width: 1100px), (max-height: 680px)')
  syncMobile()
  media.addEventListener('change', syncMobile)
  priorLayers = {
    roads_central: state.layersEnabled.roads_central,
    roads_arterial: state.layersEnabled.roads_arterial,
    roads_all: state.layersEnabled.roads_all,
    facilities: state.layersEnabled.facilities,
    metro_stops: state.layersEnabled.metro_stops,
  }
  priorExtent = state.extent
  setExtent('city')
  setRoadsVisible(false)
  setFacilitiesVisible(false)
  setMetroStopsVisible(false)
  frame = (root.value?.querySelector('.map-frame') as HTMLElement | null) ?? null
  svg = (frame?.querySelector('svg') as SVGSVGElement | null) ?? null
  if (frame) {
    // 覆盖层跟随地图框，而不是整个 stage；否则移动端会按整页高度拉伸。
    if (getComputedStyle(frame).position === 'static') frame.style.position = 'relative'
    const overlay = root.value?.querySelector('.hotspot-overlay') as SVGElement | null
    const controls = frame.querySelector('.map-controls')
    if (overlay) frame.insertBefore(overlay, controls)
  }
  if (svg) {
    syncPixelBox()
    observer = new MutationObserver(syncPixelBox)
    observer.observe(svg, { attributes: true, attributeFilter: ['viewBox'] })
  }
  frame?.addEventListener('click', onMapClick, true)
  void loadHotspots()
})

onBeforeUnmount(() => {
  media?.removeEventListener('change', syncMobile)
  observer?.disconnect()
  frame?.removeEventListener('click', onMapClick, true)
  setExtent(priorExtent)
  if (priorLayers) {
    for (const [key, value] of Object.entries(priorLayers)) {
      if (value !== undefined) state.layersEnabled[key] = value
    }
  }
})

watch(
  () => hotspotState.focusRequest?.token,
  () => {
    if (isMobile.value) drawer.value = null
  },
)
</script>

<template>
  <div ref="root" class="hotspot-page">
    <MapStage :browse="true" :focus="hotspotState.focusRequest" />
    <HotspotOverlay
      :cells="filteredHotspots"
      :clusters="hotspotState.clusters"
      :top-cells="topHotspots"
      :view="currentView"
      :pixel-box="pixelBox"
      :selected-id="hotspotState.selectedId"
    />
    <template v-if="!isMobile">
      <HotspotRanking />
      <div class="hotspot-side">
        <HotspotDetails />
        <HotspotLegend />
      </div>
    </template>
    <template v-else>
      <div class="hotspot-mobile-dock glass" role="group" aria-label="热点面板">
        <button
          type="button"
          :class="{ on: drawer === 'rank' }"
          @click="toggleDrawer('rank')"
        >
          热点排行 <span>{{ hotspotCount }}</span>
        </button>
        <button
          type="button"
          :class="{ on: drawer === 'detail' }"
          @click="toggleDrawer('detail')"
        >
          格子详情
        </button>
      </div>
      <div v-if="drawer" class="hotspot-drawer-backdrop" @click="drawer = null"></div>
      <section
        v-if="drawer === 'rank'"
        class="hotspot-drawer glass"
        role="dialog"
        aria-modal="true"
        aria-label="热点排行抽屉"
      >
        <header class="hotspot-drawer-head">
          <h2>热点排行</h2>
          <button type="button" @click="drawer = null">收起</button>
        </header>
        <HotspotRanking />
      </section>
      <section
        v-if="drawer === 'detail'"
        class="hotspot-drawer glass"
        role="dialog"
        aria-modal="true"
        aria-label="格子详情抽屉"
      >
        <header class="hotspot-drawer-head">
          <h2>格子详情</h2>
          <button type="button" @click="drawer = null">收起</button>
        </header>
        <HotspotDetails />
        <HotspotLegend />
      </section>
    </template>
    <FooterBar />
    <StatusOverlay />
    <div v-if="hotspotState.status === 'loading'" class="hotspot-status glass" role="status">
      正在加载后端热点网格…
    </div>
    <div
      v-else-if="hotspotState.status === 'mock'"
      class="hotspot-status hotspot-status-note glass"
      role="status"
    >
      {{ hotspotState.note }}
    </div>
    <div v-else-if="hotspotState.status === 'empty'" class="hotspot-state glass" role="status">
      <strong>当前尺度没有可用网格</strong>
      <p>可以切换 500 m / 1000 m，或重新加载后端结果。</p>
      <div class="hotspot-state-actions">
        <button type="button" @click="retry">重新加载</button>
      </div>
    </div>
    <div v-else-if="hotspotState.status === 'error'" class="hotspot-state glass" role="alert">
      <strong>热点数据加载失败</strong>
      <p>{{ hotspotState.error }}</p>
      <div class="hotspot-state-actions">
        <button type="button" @click="retry">重试</button>
        <button type="button" @click="loadDemoData">使用示例数据</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.hotspot-page {
  display: contents;
}

.hotspot-side {
  position: absolute;
  top: 88px;
  right: 24px;
  bottom: 24px;
  width: 326px;
  z-index: 4;
  display: flex;
  flex-direction: column;
  gap: 10px;
  overflow: auto;
}

.hotspot-side :deep(.hotspot-detail),
.hotspot-side :deep(.hotspot-legend) {
  position: static;
  inset: auto;
  width: auto;
  max-height: none;
  overflow: visible;
}

.hotspot-status {
  position: absolute;
  top: 88px;
  left: 50%;
  z-index: 6;
  transform: translateX(-50%);
  padding: 9px 16px;
  color: var(--sub);
  font-size: 12px;
  white-space: nowrap;
}

.hotspot-status-note {
  top: auto;
  bottom: 28px;
  color: var(--muted);
}

.hotspot-state {
  position: absolute;
  top: 50%;
  left: 50%;
  z-index: 35;
  width: min(420px, calc(100% - 32px));
  padding: 18px;
  transform: translate(-50%, -50%);
  text-align: center;
  color: var(--sub);
  font-size: 12px;
}

.hotspot-state strong {
  display: block;
  margin-bottom: 6px;
  color: var(--ink);
  font-size: 15px;
}

.hotspot-state p {
  line-height: 1.6;
}

.hotspot-state-actions {
  display: flex;
  justify-content: center;
  gap: 8px;
  margin-top: 14px;
}

.hotspot-state-actions button,
.hotspot-drawer-head button {
  padding: 6px 12px;
  color: var(--accent);
  border: 1px solid var(--line);
  background: var(--accent-weak);
  font-size: 12px;
}

.hotspot-mobile-dock {
  position: fixed;
  right: 12px;
  bottom: calc(12px + env(safe-area-inset-bottom));
  left: 12px;
  z-index: 20;
  display: flex;
  gap: 8px;
  padding: 8px;
  border-radius: 16px;
}

.hotspot-mobile-dock button {
  flex: 1;
  padding: 10px 8px;
  color: var(--sub);
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.64);
  font-size: 12px;
}

.hotspot-mobile-dock button.on {
  color: #fff;
  border-color: var(--accent);
  background: var(--accent);
}

.hotspot-mobile-dock span {
  margin-left: 4px;
  font-variant-numeric: tabular-nums;
  opacity: 0.8;
}

.hotspot-drawer-backdrop {
  position: fixed;
  inset: 0;
  z-index: 25;
  background: rgba(18, 40, 31, 0.2);
}

.hotspot-drawer {
  position: fixed;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 30;
  max-height: 78svh;
  padding: 16px 16px calc(20px + env(safe-area-inset-bottom));
  overflow: auto;
  border-radius: 20px 20px 0 0;
}

.hotspot-drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.hotspot-drawer-head h2 {
  color: var(--ink);
  font-size: 16px;
}

.hotspot-drawer :deep(.hotspot-rank),
.hotspot-drawer :deep(.hotspot-detail),
.hotspot-drawer :deep(.hotspot-legend) {
  position: static;
  inset: auto;
  width: auto;
  max-height: none;
  overflow: visible;
  padding: 0;
}

.hotspot-drawer :deep(.hotspot-rank h3) {
  display: none;
}

.hotspot-drawer :deep(.rank-list) {
  max-height: 52svh;
}

.hotspot-drawer :deep(.hotspot-legend) {
  margin-top: 14px;
}


@media (max-width: 1100px), (max-height: 680px) {
  .hotspot-page :deep(.hotspot-detail),
  .hotspot-page :deep(.hotspot-legend) {
    position: static;
    inset: auto;
    width: auto;
    max-height: none;
    overflow: visible;
    padding: 16px;
  }

  .hotspot-page :deep(.foot) { order: 4; }
  .hotspot-status {
    position: static;
    transform: none;
    align-self: center;
    white-space: normal;
    text-align: center;
  }
}
</style>
