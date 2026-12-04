<template>
  <footer class="foot">
    数据来源：OSM 路网 · SRTM 30 m 坡度 · ESA WorldCover 10 m 树冠 · CHAP 1 km 空气 · 高德场馆与公厕 POI
  </footer>
</template>

<style scoped>
.foot {
  position: absolute;
  left: 24px;
  bottom: 14px;
  padding: 3px 10px;
  font-size: 11.5px;
  color: var(--sub);
  background: rgba(255, 255, 255, 0.78);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  z-index: 4;
}
</style>
