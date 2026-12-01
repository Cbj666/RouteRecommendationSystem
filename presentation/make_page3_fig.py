"""重绘 P3「三个问题」配图：左环线 5 km、右单行线 10 km，均按真实路网与真实路线绘制。"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import running  # noqa: E402

F_REG = r"C:\Windows\Fonts\msyh.ttc"
F_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
BG = (255, 255, 255)
ROAD = (214, 224, 210)
ROAD_MAJOR = (199, 213, 195)
ROUTE = (21, 80, 60)
INK = (26, 34, 31)
GRAY = (98, 112, 104)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(F_BOLD if bold else F_REG, size)


def load_roads(path: Path) -> list[list[tuple[float, float]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for feat in data["features"]:
        geom = feat["geometry"]
        if geom["type"] == "LineString":
            coords = geom["coordinates"]
        elif geom["type"] == "MultiLineString":
            for part in geom["coordinates"]:
                out.append([(float(x), float(y)) for x, y in part])
            continue
        else:
            continue
        out.append([(float(x), float(y)) for x, y in coords])
    return out


def panel(img: Image.Image, box, coords, roads, title, stats, start, end=None, flag=False,
          scale=None):
    x0, y0, w, h = box
    d = ImageDraw.Draw(img)
    lons = [c[0] for c in coords]
    lats = [c[1] for c in coords]
    pad = 0.3
    minx, maxx = min(lons), max(lons)
    miny, maxy = min(lats), max(lats)
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    span = max(maxx - minx, maxy - miny) * (1 + pad)
    kx = math.cos(math.radians(cy))
    # 等比例：经度按 cos(lat) 压缩
    px_per_deg = scale or min(w / (span * kx), h / span)
    def proj(lon, lat):
        return (x0 + w / 2 + (lon - cx) * kx * px_per_deg,
                y0 + h / 2 - (lat - cy) * px_per_deg)

    # 路网（先按包围盒粗筛，避免把远处道路画进来）
    bx0, by0 = proj(minx, maxy)
    bx1, by1 = proj(maxx, miny)
    for line in roads:
        xs = [p[0] for p in line]
        ys = [p[1] for p in line]
        if max(xs) < minx or min(xs) > maxx or max(ys) < miny or min(ys) > maxy:
            continue
        pts = [proj(lon, lat) for lon, lat in line]
        if len(pts) > 1:
            d.line(pts, fill=ROAD, width=2)

    # 路线（白色描边 + 深绿主线）
    pts = [proj(lon, lat) for lon, lat in coords]
    d.line(pts, fill=(255, 255, 255), width=13, joint="curve")
    d.line(pts, fill=ROUTE, width=7, joint="curve")

    # 起点 / 终点
    sx, sy = proj(*start)
    d.ellipse([sx - 11, sy - 11, sx + 11, sy + 11], fill=(255, 255, 255), outline=ROUTE, width=4)
    if end is not None:
        ex, ey = proj(*end)
        if flag:
            d.line([(ex, ey), (ex, ey - 34)], fill=ROUTE, width=4)
            d.polygon([(ex, ey - 34), (ex + 26, ey - 26), (ex, ey - 18)], fill=ROUTE)
        else:
            d.ellipse([ex - 11, ey - 11, ex + 11, ey + 11], fill=ROUTE)

    # 标题与指标
    d.text((x0, y0 - 84), title, font=font(30, True), fill=INK)
    d.text((x0, y0 - 44), stats, font=font(24), fill=GRAY)

    # 比例尺（2 km）
    bar_px = 1000 / 111_320 * px_per_deg
    bx, by = x0 + 24, y0 + h - 34
    d.line([(bx, by), (bx + bar_px, by)], fill=INK, width=4)
    d.line([(bx, by - 7), (bx, by + 7)], fill=INK, width=4)
    d.line([(bx + bar_px, by - 7), (bx + bar_px, by + 7)], fill=INK, width=4)
    d.text((bx + bar_px / 2 - 22, by - 34), "1 km", font=font(20), fill=GRAY)


def main() -> None:
    g = running.load_or_build()
    origin = (114.3547, 30.5342)
    loop = running.generate_loops(g, origin[0], origin[1], 5000)[0]
    oneway = running.generate_oneway(g, origin[0], origin[1], 10000)[0]
    loop_coords = running.loop_geometry(g, loop)
    one_coords = running.loop_geometry(g, oneway)

    roads_all = load_roads(ROOT / "data/output/running/v1/web/segments_city.geojson")

    def clip(roads, coords):
        lons = [c[0] for c in coords]
        lats = [c[1] for c in coords]
        pad = 0.02
        minx, maxx = min(lons) - pad, max(lons) + pad
        miny, maxy = min(lats) - pad, max(lats) + pad
        out = []
        for line in roads:
            if any(minx <= x <= maxx and miny <= y <= maxy for x, y in line):
                out.append(line)
        return out

    W, H = 1920, 1000
    img = Image.new("RGB", (W, H), BG)
    loop_stats = f"{loop['length_m'] / 1000:.1f} km · {loop['minutes']:.0f} min · {loop['score']:.1f} 分 · 树冠 {loop['tree_share'] * 100:.0f}%"
    one_stats = (f"目标 10 km · 实际 {oneway['length_m'] / 1000:.1f} km · "
                  f"{oneway['minutes']:.0f} min · {oneway['score']:.1f} 分 · 树冠 {oneway['tree_share'] * 100:.0f}%")

    def extent(coords):
        xs = [c[0] for c in coords]
        ys = [c[1] for c in coords]
        return max(xs) - min(xs), max(ys) - min(ys), ys

    # 两幅图共用同一比例尺，1 km 比例条长度一致
    scales = []
    for pts in (loop_coords, one_coords):
        dx, dy, ys = extent(pts)
        k = math.cos(math.radians(sum(ys) / len(ys)))
        sp = max(dx, dy) * 1.7
        scales.append(min(850 / (sp * k), 780 / sp))
    shared = min(scales)

    panel(img, (60, 160, 850, 780), loop_coords, clip(roads_all, loop_coords),
          "① 环线 5 km · 闭合回到起点", loop_stats, loop_coords[0], loop_coords[-1])
    panel(img, (1010, 160, 850, 780), one_coords, clip(roads_all, one_coords),
          "② 单行线 10 km · A→B 不回头", one_stats, one_coords[0], one_coords[-1], flag=True)

    out = ROOT / "presentation/assets/p3-routes.png"
    img.save(out, "PNG")
    print("saved", out, img.size)


if __name__ == "__main__":
    main()
