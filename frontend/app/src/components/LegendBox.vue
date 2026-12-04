<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { activeLoop, state } from '../stores/planner'
import { GRADE_BINS, GRADE_COLORS, GRADE_LABELS } from '../lib/color'
import { fmtKm } from '../lib/format'

const length = computed(() => {
  const m = activeLoop.value?.properties.length_m
  return m ? fmtKm(m) : '—'
})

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

  // 元素当前在 stage 本地坐标系中的默认锚点位置（不含当前 offset）
  const elRect = el.getBoundingClientRect()
  const baseLeft = (elRect.left - stageRect.left) / scaleX - offset.value.x
  const baseTop = (elRect.top - stageRect.top) / scaleY - offset.value.y
  const elW = el.offsetWidth
  const elH = el.offsetHeight

  const margin = 12
  const topLimit = 72 // 避开顶部 64px 导航栏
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
    class="legend glass"
    :class="{ dragging }"
    :style="boxStyle"
    title="可拖动调整图例位置"
    @pointerdown="onPointerDown"
  >
    <h5 class="legend-head">慢跑适宜性<span class="drag-hint" aria-hidden="true">⋮⋮</span></h5>
    <div v-for="(label, index) in GRADE_LABELS" :key="label" class="grade-row">
      <i :style="{ background: GRADE_COLORS[index] }"></i>{{ label }}
      {{
        index === 0
          ? '≤ ' + GRADE_BINS[0]
          : index === 4
            ? '> ' + GRADE_BINS[3]
            : '(' + GRADE_BINS[index - 1] + ', ' + GRADE_BINS[index] + ']'
      }}
    </div>

    <div class="poi-legend">
      <div class="poi-row">
        <span class="sym sym-facility" aria-hidden="true"></span>运动场馆
      </div>
      <div class="poi-row">
        <span class="sym sym-toilet" aria-hidden="true"></span>公共厕所
      </div>
      <div class="poi-row">
        <span class="sym sym-toilet sym-accessible" aria-hidden="true"></span>无障碍公厕
      </div>
      <div class="poi-row">
        <span class="sym sym-cluster" aria-hidden="true"></span>整城设施聚合（越大越多）
      </div>
    </div>

    <div v-if="state.tab === 'loops'" class="lk">
      <span class="line" aria-hidden="true"></span>推荐路线 {{ length }}
    </div>
  </div>
</template>

<style scoped>
.grade-row {
  display: flex;
  gap: 8px;
  align-items: center;
  font-size: 12px;
  line-height: 1.6;
}
.grade-row i {
  display: inline-block;
  width: 14px;
  height: 4px;
}
.legend {
  position: absolute;
  right: 24px;
  bottom: 24px;
  padding: 12px 16px;
  font-size: 12px;
  color: var(--sub);
  z-index: 5;
  cursor: grab;
  user-select: none;
  touch-action: none;
}

.legend.dragging {
  cursor: grabbing;
}

h5 {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  color: var(--ink);
  font-weight: 600;
  margin-bottom: 6px;
}

.drag-hint {
  font-size: 11px;
  letter-spacing: -1px;
  color: var(--faint);
}

.poi-legend {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--line);
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.poi-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 11.5px;
  line-height: 1.35;
}

.sym {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
}

.sym-facility {
  width: 10px;
  height: 10px;
  margin-inline: 2px;
  background: #c2410c;
  border-radius: 2px;
  box-shadow: 0 0 0 1px #fff;
}

.sym-toilet {
  width: 10px;
  height: 10px;
  margin-inline: 2px;
  background: #1d4ed8;
  border-radius: 50%;
  box-shadow: 0 0 0 1.5px #fff, 0 0 0 2px rgba(29, 78, 216, 0.28);
  position: relative;
}

.sym-accessible::after {
  content: '';
  width: 3.5px;
  height: 3.5px;
  border-radius: 50%;
  background: #fff;
}

.sym-cluster {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: #374151;
  color: #fff;
  font-size: 9px;
  font-weight: 700;
  box-shadow: 0 0 0 1px #fff;
}

.lk {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--line);
  white-space: nowrap;
}

.line {
  width: 14px;
  height: 3px;
  background: #1b1b1b;
  display: inline-block;
  flex: none;
}
</style>
