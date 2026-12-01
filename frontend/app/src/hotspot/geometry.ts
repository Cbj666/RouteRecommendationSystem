import { project, type ViewBox } from '../lib/projection'
import type { PolygonLikeGeometry } from '../types'
import type { HotspotCell } from './types'

function ringPath(ring: [number, number][], view: ViewBox): string {
  return ring
    .map(([lng, lat], index) => {
      const [x, y] = project(view, lng, lat)
      return `${index ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`
    })
    .join('') + 'Z'
}

export function geometryPath(geometry: PolygonLikeGeometry, view: ViewBox): string {
  if (geometry.type === 'Polygon') {
    return geometry.coordinates.map((ring) => ringPath(ring, view)).join('')
  }
  return geometry.coordinates
    .map((polygon) => polygon.map((ring) => ringPath(ring, view)).join(''))
    .join('')
}

/** 网格多边形或 mock 矩形 → SVG path。 */
export function cellPath(cell: HotspotCell, view: ViewBox): string {
  if (cell.geometry) return geometryPath(cell.geometry, view)
  const halfW = (cell.widthLng ?? 0) / 2
  const halfH = (cell.heightLat ?? 0) / 2
  const [x0, y0] = project(view, cell.lng - halfW, cell.lat + halfH)
  const [x1, y1] = project(view, cell.lng + halfW, cell.lat - halfH)
  return `M${x0.toFixed(1)},${y0.toFixed(1)}L${x1.toFixed(1)},${y0.toFixed(1)}L${x1.toFixed(1)},${y1.toFixed(1)}L${x0.toFixed(1)},${y1.toFixed(1)}Z`
}

function pointInRing(lng: number, lat: number, ring: [number, number][]): boolean {
  let inside = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i]
    const [xj, yj] = ring[j]
    if ((yi > lat) !== (yj > lat) && lng < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) {
      inside = !inside
    }
  }
  return inside
}

function pointInPolygon(lng: number, lat: number, rings: [number, number][][]): boolean {
  if (!rings.length || !pointInRing(lng, lat, rings[0])) return false
  return !rings.slice(1).some((ring) => pointInRing(lng, lat, ring))
}

/** 点击命中：真实多边形用射线法，mock 矩形保留原逻辑。 */
export function pointInCell(lng: number, lat: number, cell: HotspotCell): boolean {
  if (cell.geometry) {
    if (cell.geometry.type === 'Polygon') {
      return pointInPolygon(lng, lat, cell.geometry.coordinates)
    }
    return cell.geometry.coordinates.some((polygon) => pointInPolygon(lng, lat, polygon))
  }
  return (
    Math.abs(lng - cell.lng) <= (cell.widthLng ?? 0) / 2 &&
    Math.abs(lat - cell.lat) <= (cell.heightLat ?? 0) / 2
  )
}
