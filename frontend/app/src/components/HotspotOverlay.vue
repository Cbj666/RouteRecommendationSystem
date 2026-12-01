<script setup lang="ts">
import { computed } from 'vue'
import { cellPath, geometryPath } from '../hotspot/geometry'
import type { HotspotCell, HotspotCluster } from '../hotspot/types'
import { segmentColor } from '../lib/color'
import { project, type ViewBox } from '../lib/projection'

const props = defineProps<{
  cells: HotspotCell[]
  clusters: HotspotCluster[]
  topCells: HotspotCell[]
  view: ViewBox
  pixelBox: string
  selectedId: string
}>()

/**
 * 同一颜色/状态的格合并成一条 path。13,744 个格 → 最多十几条 path，
 * 大幅降低 SVG DOM 和重绘压力；点击命中仍在 HotspotPage 里用几何数组判断。
 */
const fillBuckets = computed(() => {
  const buckets = new Map<
    string,
    { fill: string; opacity: number; parts: string[] }
  >()
  for (const cell of props.cells) {
    if (cell.id === props.selectedId) continue
    const insufficient = cell.eligible === false
    const key = insufficient
      ? 'insufficient'
      : `${segmentColor(cell.score, cell.grade)}|${cell.isHotspot ? 'hot' : 'normal'}`
    let bucket = buckets.get(key)
    if (!bucket) {
      bucket = {
        fill: insufficient ? '#d7ddda' : segmentColor(cell.score, cell.grade),
        opacity: insufficient ? 0.35 : cell.isHotspot ? 0.56 : 0.42,
        parts: [],
      }
      buckets.set(key, bucket)
    }
    bucket.parts.push(cellPath(cell, props.view))
  }
  return [...buckets.values()].map((bucket) => ({
    fill: bucket.fill,
    opacity: bucket.opacity,
    d: bucket.parts.join(''),
  }))
})

const selectedCell = computed(
  () => props.cells.find((cell) => cell.id === props.selectedId) ?? null,
)
const selectedPath = computed(() =>
  selectedCell.value ? cellPath(selectedCell.value, props.view) : '',
)
const clusterPath = computed(() =>
  props.clusters
    .map((cluster) => geometryPath(cluster.geometry, props.view))
    .join(''),
)
const markerScale = computed(() => {
  const width = Number(props.pixelBox.trim().split(/\s+/)[2])
  return Number.isFinite(width) && width > 0 ? width / 1600 : 1
})
const markers = computed(() => {
  const scale = markerScale.value
  return props.topCells.map((cell) => {
    const [x, y] = project(props.view, cell.lng, cell.lat)
    return {
      cell,
      x,
      y,
      radius: 9 * scale,
      fontSize: 9 * scale,
      strokeWidth: 1.6 * scale,
    }
  })
})
</script>

<template>
  <svg
    class="hotspot-overlay"
    :viewBox="pixelBox"
    preserveAspectRatio="none"
    aria-hidden="true"
  >
    <path
      v-for="(bucket, index) in fillBuckets"
      :key="index"
      class="hotspot-fill"
      :d="bucket.d"
      :fill="bucket.fill"
      :fill-opacity="bucket.opacity"
      stroke="none"
    />
    <path
      v-if="selectedPath"
      class="hotspot-selected-fill"
      :d="selectedPath"
      :fill="selectedCell?.eligible === false ? '#d7ddda' : segmentColor(selectedCell?.score ?? 0, selectedCell?.grade)"
      fill-opacity="0.82"
      stroke="none"
    />
    <path
      v-if="selectedPath"
      class="hotspot-selected-outline"
      :d="selectedPath"
      fill="none"
      stroke="#1f2a26"
      stroke-width="2.2"
      stroke-linejoin="round"
      vector-effect="non-scaling-stroke"
    />
    <path
      v-if="selectedPath"
      class="hotspot-selected-halo"
      :d="selectedPath"
      fill="none"
      stroke="#1f2a26"
      stroke-width="5"
      stroke-opacity="0.18"
      stroke-linejoin="round"
      vector-effect="non-scaling-stroke"
    />
    <path
      v-if="clusterPath"
      class="hotspot-clusters"
      :d="clusterPath"
      fill="none"
      stroke="#15503c"
      stroke-width="1.8"
      stroke-opacity="0.58"
      stroke-linejoin="round"
      vector-effect="non-scaling-stroke"
    />
    <g class="hotspot-top-marks">
      <g v-for="marker in markers" :key="marker.cell.id">
        <circle
          :cx="marker.x"
          :cy="marker.y"
          :r="marker.radius"
          fill="#15503c"
          stroke="#fff"
          :stroke-width="marker.strokeWidth"
        />
        <text
          :x="marker.x"
          :y="marker.y"
          text-anchor="middle"
          dominant-baseline="central"
          fill="#fff"
          :font-size="marker.fontSize"
          font-weight="700"
        >
          {{ marker.cell.rank }}
        </text>
      </g>
    </g>
  </svg>
</template>

<style scoped>
.hotspot-overlay {
  position: absolute;
  inset: 0;
  z-index: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}
</style>
