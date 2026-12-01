# -*- coding: utf-8 -*-
"""绘制答辩用热点地图：全市 1000 m 总览 + 东湖/武大 500 m 细节。

输入均来自 `data/output/running/v1/hotspot/`，不重新计算分析结果。
输出：`presentation/热点图.png`
"""
from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.patheffects import withStroke
from shapely.geometry import box

matplotlib.use("Agg")
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "data" / "output" / "running" / "v1" / "hotspot"
BOUNDARY = ROOT / "data" / "processed" / "v1" / "wuhan_boundary.geojson"
WATER_GREEN = ROOT / "data" / "output" / "running" / "v1" / "web" / "water_green.geojson"
OUT = ROOT / "presentation" / "热点图.png"

COLORS = ["#d94f4f", "#e8a33d", "#8fbf6a", "#2e7a5d", "#15503c"]
BINS = [0, 35, 50, 65, 80, 100]
CMAP = ListedColormap(COLORS)
NORM = BoundaryNorm(BINS, CMAP.N)


def _metric(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    return gdf.to_crs(32650) if gdf.crs is not None else gdf


def _read(name: str) -> gpd.GeoDataFrame:
    return _metric(gpd.read_file(RUN / name))


def _map_panel(ax, grid, clusters, top, context, water, green, boundary):
    """画一张网格地图；返回展示范围，便于对齐 inset。"""
    water.plot(ax=ax, color="#cfe3f3", edgecolor="#a9c8e0", linewidth=0.3, zorder=1)
    green.plot(ax=ax, color="#dcecd6", edgecolor="#b7d4ad", linewidth=0.25, zorder=1)
    boundary.plot(ax=ax, facecolor="none", edgecolor="#b9c9c2", linewidth=1.0, zorder=2)

    # 样本不足单独灰显；有效格按五档离散色带绘制。
    invalid = grid.loc[~grid["eligible"]]
    valid = grid.loc[grid["eligible"]]
    invalid.plot(ax=ax, color="#d7ddda", edgecolor="white", linewidth=0.15, alpha=0.55, zorder=3)
    valid.plot(
        ax=ax, column="score", cmap=CMAP, norm=NORM,
        edgecolor="white", linewidth=0.16, alpha=0.88, zorder=4,
    )

    if len(clusters):
        clusters.boundary.plot(ax=ax, color="#15503c", linewidth=1.8, alpha=0.78, zorder=6)
        for _, cluster in clusters.sort_values("mean_score", ascending=False).head(5).iterrows():
            point = cluster.geometry.centroid
            ax.text(
                point.x, point.y, str(cluster["cluster_name"]),
                ha="center", va="center", fontsize=7.2, color="#15503c",
                path_effects=[withStroke(linewidth=2.0, foreground="white")], zorder=8,
            )

    # Top10 编号点（坐标来自 500 m top20；坐标本身是 WGS84）。
    top_points = gpd.GeoDataFrame(
        top[:10].copy(),
        geometry=gpd.points_from_xy([x["center_lng"] for x in top[:10]],
                                    [x["center_lat"] for x in top[:10]]),
        crs=4326,
    ).to_crs(32650)
    ax.scatter(
        top_points.geometry.x, top_points.geometry.y,
        s=150, c="#15503c", edgecolors="white", linewidths=1.2, zorder=10,
    )
    for _, row in top_points.iterrows():
        ax.text(
            row.geometry.x, row.geometry.y, str(int(row["rank"])),
            ha="center", va="center", color="white", fontsize=8, fontweight="bold",
            path_effects=[withStroke(linewidth=2.2, foreground="#15503c")], zorder=11,
        )

    minx, miny, maxx, maxy = context.total_bounds
    ax.set_xlim(minx, maxx)
    ax.set_ylim(miny, maxy)
    ax.set_aspect("equal")
    ax.set_axis_off()


def _detail_bbox(clusters_500, boundary):
    """优先取“东湖磨山”簇；找不到时用东湖—武大固定窗口。"""
    named = clusters_500[clusters_500["cluster_name"].astype(str).str.contains("东湖磨山", na=False)]
    if len(named):
        bbox = named.total_bounds
    else:
        # 用 WGS84 固定窗口，避免强依赖某个簇是否被命名。
        bbox = gpd.GeoSeries([box(114.32, 30.49, 114.48, 30.58)], crs=4326).to_crs(32650).total_bounds
    minx, miny, maxx, maxy = bbox
    pad = 1800
    return minx - pad, miny - pad, maxx + pad, maxy + pad


def main() -> int:
    top = json.loads((RUN / "top20.json").read_text(encoding="utf-8"))
    boundary = _metric(gpd.read_file(BOUNDARY))
    context = _metric(gpd.read_file(BOUNDARY))
    water_green = _metric(gpd.read_file(WATER_GREEN))
    water = water_green[water_green["kind"] == "water"]
    green = water_green[water_green["kind"] == "green"]

    grid_1000 = _read("grid_1000m.geojson")
    clusters_1000 = _read("hotspots_1000m.geojson")
    grid_500 = _read("grid_500m.geojson")
    clusters_500 = _read("hotspots.geojson")

    fig = plt.figure(figsize=(16, 10), facecolor="white")
    main_ax = fig.add_axes([0.035, 0.06, 0.60, 0.84])
    detail_ax = fig.add_axes([0.67, 0.28, 0.30, 0.57])

    _map_panel(main_ax, grid_1000, clusters_1000, top, context, water, green, boundary)
    fig.text(
        0.035, 0.965, "武汉跑步热点地图 · 1000 m 总览",
        fontsize=20, fontweight="bold", color="#1f2a26", va="top",
    )
    fig.text(
        0.035, 0.932,
        "按路段长度加权 · Gi* 热点簇 · 编号为 Top10（500 m 格分）",
        fontsize=10, color="#5f6f68", va="top",
    )

    # 500 m 细节窗口
    minx, miny, maxx, maxy = _detail_bbox(clusters_500, boundary)
    detail_ax.set_xlim(minx, maxx)
    detail_ax.set_ylim(miny, maxy)
    detail_ax.set_aspect("equal")
    water.plot(ax=detail_ax, color="#cfe3f3", edgecolor="#a9c8e0", linewidth=0.4, zorder=1)
    green.plot(ax=detail_ax, color="#dcecd6", edgecolor="#b7d4ad", linewidth=0.3, zorder=1)
    view_box = box(minx, miny, maxx, maxy)
    valid_500 = grid_500[(grid_500["eligible"]) & grid_500.intersects(view_box)]
    invalid_500 = grid_500[(~grid_500["eligible"]) & grid_500.intersects(view_box)]
    if len(invalid_500):
        invalid_500.plot(ax=detail_ax, color="#d7ddda", edgecolor="white", linewidth=0.2, alpha=0.55, zorder=3)
    if len(valid_500):
        valid_500.plot(
            ax=detail_ax, column="score", cmap=CMAP, norm=NORM,
            edgecolor="white", linewidth=0.35, alpha=0.9, zorder=4,
        )
    clusters_500.boundary.plot(ax=detail_ax, color="#15503c", linewidth=1.6, alpha=0.8, zorder=6)
    detail_ax.set_title("500 m 细节 · 东湖—武大片区", fontsize=13, fontweight="bold", pad=7)
    detail_ax.set_axis_off()

    # 图例
    legend_handles = [
        Patch(facecolor=COLORS[i], edgecolor="none", label=label)
        for i, label in enumerate(["差 ≤35", "一般 (35,50]", "较好 (50,65]", "好 (65,80]", "很好 >80"])
    ]
    legend_handles += [
        Line2D([0], [0], color="#15503c", linewidth=2, label="热点簇轮廓"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#15503c",
               markeredgecolor="white", markersize=8, label="Top10 编号"),
        Patch(facecolor="#d7ddda", edgecolor="none", label="样本不足"),
    ]
    main_ax.legend(
        handles=legend_handles, loc="lower left", fontsize=8.5, frameon=True,
        facecolor="white", edgecolor="#e6ede9", framealpha=0.92, ncol=2,
    )

    summary = json.loads((RUN / "summary.json").read_text(encoding="utf-8"))
    g500, g1000 = summary["grids"]["500"], summary["grids"]["1000"]
    cluster_counts = summary.get("clusters_by_grid", {"500": 55, "1000": 21})
    stats = (
        f"500 m：{g500['cells']:,} 格 / {g500['eligible_cells']:,} 有效，"
        f"{g500['hotspot_cells']:,} 热点格，{cluster_counts.get('500', '—')} 簇\n"
        f"1000 m：{g1000['cells']:,} 格 / {g1000['eligible_cells']:,} 有效，"
        f"{g1000['hotspot_cells']:,} 热点格，{cluster_counts.get('1000', '—')} 簇"
    )
    fig.text(
        0.67, 0.20, stats, fontsize=9.5, color="#5f6f68", va="top", linespacing=1.55,
        bbox=dict(boxstyle="round,pad=0.6", facecolor="#f7faf7", edgecolor="#e6ede9"),
    )
    fig.text(
        0.67, 0.10,
        "口径：热点是高分路段聚集，不是跑者流量。\n"
        "数据：OSM 路网 + 六维评分；网格锚定 EPSG:32650。",
        fontsize=8.5, color="#8a9a93", va="top", linespacing=1.5,
    )
    fig.text(
        0.035, 0.025,
        "数据来源：OSM 路网 · 评分数据集 running/v1 · 热点产物 hotspot/ · 2026-11-30",
        fontsize=8.5, color="#8a9a93",
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
