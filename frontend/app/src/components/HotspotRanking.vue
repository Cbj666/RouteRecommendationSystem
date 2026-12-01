<script setup lang="ts">
import type { HotspotScale } from '../hotspot/types'
import {
  filteredHotspots,
  focusHotspot,
  hotspotCount,
  hotspotState,
  setFacilitiesVisible,
  setMetroStopsVisible,
  setRoadsVisible,
  setHotspotFilter,
  setHotspotScale,
} from '../stores/hotspot'

const scales: HotspotScale[] = [1000, 500]
</script>

<template>
  <aside class="hotspot-rank glass" aria-label="热点排行榜">
    <header>
      <h3>武汉跑步热点地图</h3>
      <p>{{ hotspotState.note }}</p>
    </header>

    <div class="filters" role="group" aria-label="热点筛选">
      <button
        type="button"
        :class="{ on: hotspotState.filter === 'all' }"
        @click="setHotspotFilter('all')"
      >
        全部
      </button>
      <button
        type="button"
        :class="{ on: hotspotState.filter === 'hotspot' }"
        @click="setHotspotFilter('hotspot')"
      >
        仅热点 <span>{{ hotspotCount }}</span>
      </button>
    </div>

    <div class="filters" role="group" aria-label="网格尺度">
      <button
        v-for="scale in scales"
        :key="scale"
        type="button"
        :class="{ on: hotspotState.scale === scale }"
        :disabled="hotspotState.status === 'loading'"
        @click="setHotspotScale(scale)"
      >
        {{ scale }} m
      </button>
    </div>

    <div class="filters layer-filters" role="group" aria-label="底图图层">
      <span class="layer-label">底图</span>
      <button
        type="button"
        class="facility-toggle"
        :class="{ on: hotspotState.facilitiesVisible }"
        title="显示/隐藏运动场馆点图层"
        @click="setFacilitiesVisible(!hotspotState.facilitiesVisible)"
      >
        场馆
      </button>
      <button
        type="button"
        :class="{ on: hotspotState.roadsVisible }"
        title="显示/隐藏评分路网"
        @click="setRoadsVisible(!hotspotState.roadsVisible)"
      >
        路网
      </button>
      <button
        type="button"
        :class="{ on: hotspotState.metroStopsVisible }"
        title="显示/隐藏地铁站点"
        @click="setMetroStopsVisible(!hotspotState.metroStopsVisible)"
      >
        地铁
      </button>
    </div>

    <ol class="rank-list">
      <li
        v-for="cell in filteredHotspots.slice(0, 20)"
        :key="cell.id"
        :class="{ on: cell.id === hotspotState.selectedId, hot: cell.isHotspot }"
        @click="focusHotspot(cell.id)"
      >
        <span class="rank num">{{ cell.rank }}</span>
        <span class="name">
          <b>{{ cell.name }}</b>
          <small>{{ cell.cluster }} · {{ Math.round(cell.lenM) }} m</small>
        </span>
        <span class="score num">{{ cell.score.toFixed(1) }}</span>
      </li>
    </ol>

    <p class="foot">点击榜单或地图格子查看六维详情。</p>
  </aside>
</template>

<style scoped>
.hotspot-rank {
  position: absolute;
  top: 88px;
  left: 24px;
  bottom: 24px;
  width: 306px;
  padding: 18px;
  z-index: 4;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

header {
  flex: none;
}

h3 {
  font-size: 17px;
  line-height: 1.3;
}

header p {
  margin-top: 4px;
  color: var(--muted);
  font-size: 11px;
  line-height: 1.45;
}

.filters {
  display: flex;
  gap: 6px;
  margin: 14px 0 10px;
  flex: none;
}

.filters button {
  padding: 5px 10px;
  border: 1px solid var(--line);
  color: var(--sub);
  font-size: 11.5px;
  line-height: 1.4;
  background: rgba(255, 255, 255, 0.55);
  white-space: nowrap;
}

.filters button.on {
  color: var(--accent);
  border-color: rgba(21, 80, 60, 0.35);
  background: var(--accent-weak);
  font-weight: 600;
}

.filters button:disabled {
  cursor: wait;
  opacity: 0.55;
}

.filters span {
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}

.layer-filters {
  margin-top: -4px;
}

.layer-label {
  align-self: center;
  font-size: 10.5px;
}

.rank-list {
  list-style: none;
  overflow: auto;
  min-height: 0;
  margin: 0 -6px;
  padding: 0 6px;
  scrollbar-width: thin;
}

.rank-list li {
  display: grid;
  grid-template-columns: 26px 1fr auto;
  gap: 8px;
  align-items: center;
  padding: 8px 6px;
  border-bottom: 1px solid var(--line);
  cursor: pointer;
}

.rank-list li:hover {
  background: rgba(231, 241, 234, 0.55);
}

.rank-list li.on {
  background: var(--accent-weak);
  box-shadow: inset 3px 0 0 var(--accent);
}

.rank {
  width: 22px;
  height: 22px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  color: var(--muted);
  background: rgba(21, 80, 60, 0.06);
  font-size: 10.5px;
}

.rank-list li:nth-child(-n + 3) .rank {
  color: #fff;
  background: var(--accent);
}

.name {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.name b {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12.5px;
  font-weight: 600;
}

.name small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--muted);
  font-size: 10.5px;
}

.score {
  color: var(--accent);
  font-size: 13px;
  font-weight: 700;
}

.rank-list li.hot .score::before {
  content: '';
  display: inline-block;
  width: 5px;
  height: 5px;
  margin-right: 4px;
  border-radius: 50%;
  background: #d94f4f;
  vertical-align: 2px;
}

.foot {
  flex: none;
  padding-top: 10px;
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.5;
}
</style>
