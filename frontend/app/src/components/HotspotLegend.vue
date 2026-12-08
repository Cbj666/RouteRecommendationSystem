<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { GRADE_BINS, GRADE_LABELS, HOTSPOT_COLORS } from '../lib/color'

const boxRef = ref<HTMLElement | null>(null)
const offset = ref({ x: 0, y: 0 })
const dragging = ref(false)

let dragState: {
  pointerId: number
  startX: number
  startY: number
  baseX: number
  baseY: number
  scaleX: number
  scaleY: number
  minX: number
  maxX: number
  minY: number
  maxY: number
} | null = null

const boxStyle = computed(() =>
  offset.value.x || offset.value.y
    ? { transform: `translate3d(${offset.value.x.toFixed(1)}px, ${offset.value.y.toFixed(1)}px, 0)` }
    : undefined,
)

function onPointerDown(event: PointerEvent): void {
  if (event.button !== 0) return
  if (window.matchMedia('(max-width: 1100px), (max-height: 680px)').matches) return
  const el = boxRef.value
  const stage = el?.closest('.stage') as HTMLElement | null
  if (!el || !stage) return

  const stageRect = stage.getBoundingClientRect()
  const scaleX = stage.clientWidth > 0 ? stageRect.width / stage.clientWidth : 1
  const scaleY = stage.clientHeight > 0 ? stageRect.height / stage.clientHeight : 1

  const elRect = el.getBoundingClientRect()
  const baseLeft = (elRect.left - stageRect.left) / scaleX - offset.value.x
  const baseTop = (elRect.top - stageRect.top) / scaleY - offset.value.y
  const elW = el.offsetWidth
  const elH = el.offsetHeight

  const margin = 12
  const topLimit = 72
  dragState = {
    pointerId: event.pointerId,
    startX: event.clientX,
    startY: event.clientY,
    baseX: offset.value.x,
    baseY: offset.value.y,
    scaleX,
    scaleY,
    minX: margin - baseLeft,
    maxX: stage.clientWidth - margin - elW - baseLeft,
    minY: topLimit - baseTop,
    maxY: stage.clientHeight - margin - elH - baseTop,
  }
  dragging.value = true
  try {
    el.setPointerCapture(event.pointerId)
  } catch {
    /* 合成事件可能无活动指针 */
  }
  window.addEventListener('pointermove', onPointerMove)
  window.addEventListener('pointerup', onPointerUp)
  window.addEventListener('pointercancel', onPointerUp)
}

function onPointerMove(event: PointerEvent): void {
  if (!dragState || event.pointerId !== dragState.pointerId) return
  const dx = (event.clientX - dragState.startX) / dragState.scaleX
  const dy = (event.clientY - dragState.startY) / dragState.scaleY
  const nextX = Math.min(dragState.maxX, Math.max(dragState.minX, dragState.baseX + dx))
  const nextY = Math.min(dragState.maxY, Math.max(dragState.minY, dragState.baseY + dy))
  offset.value = { x: nextX, y: nextY }
}

function onPointerUp(event: PointerEvent): void {
  if (!dragState || event.pointerId !== dragState.pointerId) return
  try {
    boxRef.value?.releasePointerCapture(event.pointerId)
  } catch {
    /* 忽略 */
  }
  stopDrag()
}

function stopDrag(): void {
  dragState = null
  dragging.value = false
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', onPointerUp)
  window.removeEventListener('pointercancel', onPointerUp)
}

onBeforeUnmount(stopDrag)
</script>

<template>
  <div
    ref="boxRef"
    class="legend hotspot-legend glass"
    :class="{ dragging }"
    :style="boxStyle"
    title="可拖动调整图例位置"
    @pointerdown="onPointerDown"
  >
    <h5>网格评分<span class="drag-hint" aria-hidden="true">⋮⋮</span></h5>
    <div v-for="(label, index) in GRADE_LABELS" :key="label" class="grade-row">
      <i :style="{ background: HOTSPOT_COLORS[index] }"></i>{{ label }}
      {{ index === 0 ? '≤ ' + GRADE_BINS[0] : index === 4 ? '> ' + GRADE_BINS[3] : '(' + GRADE_BINS[index - 1] + ', ' + GRADE_BINS[index] + ']' }}
    </div>
    <div class="keys">
      <span><i class="hotspot-swatch"></i>热点格</span>
      <span><i class="selected-swatch"></i>当前格</span>
      <span><i class="number-swatch">1</i>前20</span>
    </div>
  </div>
</template>

<style scoped>
.hotspot-legend {
  position: absolute;
  right: 24px;
  bottom: 24px;
  padding: 12px 16px;
  z-index: 5;
  color: var(--sub);
  font-size: 12px;
  cursor: grab;
  user-select: none;
  touch-action: none;
}

.hotspot-legend.dragging {
  cursor: grabbing;
}

h5 {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
  color: var(--ink);
  font-size: 12px;
  font-weight: 600;
}

.drag-hint {
  font-size: 11px;
  letter-spacing: -1px;
  color: var(--faint);
}

.grade-row {
  display: flex;
  gap: 8px;
  align-items: center;
  line-height: 1.6;
}

.grade-row i {
  display: inline-block;
  width: 14px;
  height: 4px;
}

.keys {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-top: 7px;
  white-space: nowrap;
}

.keys span {
  display: inline-flex;
  gap: 5px;
  align-items: center;
}

.hotspot-swatch,
.selected-swatch {
  display: inline-block;
  width: 14px;
  height: 8px;
}

.hotspot-swatch {
  border: 1px solid var(--accent);
  background: rgba(21, 80, 60, 0.18);
}

.selected-swatch {
  border: 2px solid #1f2a26;
  background: rgba(21, 80, 60, 0.34);
}

.number-swatch {
  display: inline-grid;
  width: 13px;
  height: 13px;
  place-items: center;
  border-radius: 50%;
  color: #fff;
  background: #15503c;
  font-size: 8px;
  font-style: normal;
  font-weight: 700;
}
</style>

