# -*- coding: utf-8 -*-
"""全城 1,288 格（2.5 km）× 5 km 闭合环线空间扫描与实测结论生成脚本。

所属模块：离线空间分析层。

作用：
1. 读取 ``data/output/running/v1/hotspot/grid.json`` 的全城 1,288 个 2.5 km 网格起点；
2. 用 ``frontend/app/public/geo/water.geojson``（EPSG:32650 内缩 120 m）过滤水体中心；
3. 对每个有效陆地起点调用 ``app.running.generate_loops`` 实测 5 km 闭合环线；
4. 同时记录偏好匹配分（``top3_pref`` / ``best_pref``）与六维综合分（``top3_seg6`` / ``best_seg6``）；
5. 产出逐格 CSV、GeoJSON、全城空间统计 JSON 与两张空间结论图。

用法：
    .\\.venv\\Scripts\\python.exe backend\\scripts\\scan_citywide_loops.py --workers 8
    .\\.venv\\Scripts\\python.exe backend\\scripts\\scan_citywide_loops.py --plot-only
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import math
import sys
import time
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch
import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.stats import pearsonr, spearmanr
from shapely.geometry import Point, box
from shapely.ops import unary_union
from shapely.prepared import prep

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app import paths, running  # noqa: E402

GRID_JSON = paths.OUTPUT / "running" / "v1" / "hotspot" / "grid.json"
WATER_GEOJSON = ROOT / "frontend" / "app" / "public" / "geo" / "water.geojson"
BOUNDARY_GEOJSON = paths.V1 / "wuhan_boundary.geojson"
OLD50_CSV = paths.OUTPUT / "running" / "v1" / "demo" / "hotspots_kept.csv"
OUT_DIR = paths.OUTPUT / "running" / "v1" / "citywide_scan"

TARGET_M = 5000
PREFS = {"green": 1.0, "safe": 1.0, "flat": 0.6}
MAX_CANDIDATES = 8
MAX_SNAP_M = 1000.0

# 市中心参考点：长江汉江交汇南岸嘴（与全城圈层口径一致）
CENTER_LNG, CENTER_LAT = 114.285, 30.558
RING_EDGES = [0.0, 8.0, 15.0, 25.0, 45.0, 999.0]
RING_LABELS = ["0-8 km（核心圈）", "8-15 km（中心城区外围）", "15-25 km（近郊圈）", "25-45 km（远郊圈）", ">45 km（远郊边缘）"]
DIRECTIONS = ["北", "东北", "东", "东南", "南", "西南", "西", "西北"]

# 原 50 点中心城区扫描框
OLD50_BBOX = (114.19, 30.47, 114.46, 30.63)

_WORKER_GRAPH: running.RunGraph | None = None

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False


def _init_worker() -> None:
    """在每个子进程中加载一次跑步路网图并预建 KD-tree。"""
    global _WORKER_GRAPH
    g = running.load_or_build()
    g.warm()
    _WORKER_GRAPH = g


def _sector_of(dx: float, dy: float) -> str:
    """把相对市中心的东/北位移转成八方位。"""
    angle = math.degrees(math.atan2(dx, dy)) % 360.0
    return DIRECTIONS[int((angle + 22.5) // 45) % 8]


def _scan_one(task: dict) -> dict:
    """对单个 2.5 km 网格中心运行 5 km 闭合环线生成并汇总指标。"""
    g = _WORKER_GRAPH
    assert g is not None

    lng = float(task["lng"])
    lat = float(task["lat"])
    in_water = bool(task["in_water"])
    origin, snap_m = g.nearest(lng, lat)

    base = {
        "id": task["id"],
        "row": int(task["row"]),
        "col": int(task["col"]),
        "name": task["name"],
        "cluster": task["cluster"],
        "lng": lng,
        "lat": lat,
        "widthLng": float(task["widthLng"]),
        "heightLat": float(task["heightLat"]),
        "dist_center_km": round(float(task["dist_center_km"]), 2),
        "ring": task["ring"],
        "sector": task["sector"],
        "in_water": in_water,
        "origin_snap_m": round(float(snap_m), 1),
        "grid_score": float(task["score"]),
        "grid_grade": task["grade"],
        "grid_n_seg": int(task["nSeg"]),
        "grid_len_m": float(task["lenM"]),
        "grid_is_hotspot": bool(task["isHotspot"]),
        "grid_s_safety": float(task["subs"]["s_safety"]),
        "grid_s_green": float(task["subs"]["s_green"]),
        "grid_s_slope": float(task["subs"]["s_slope"]),
        "grid_s_cross": float(task["subs"]["s_cross"]),
        "grid_s_fac": float(task["subs"]["s_fac"]),
        "grid_s_air": float(task["subs"]["s_air"]),
    }

    empty_metrics = {
        "n_loops": 0,
        "best_pref": np.nan,
        "top3_pref": np.nan,
        "worst_pref": np.nan,
        "spread_pref": np.nan,
        "top3_spread_pref": np.nan,
        "best_seg6": np.nan,
        "top3_seg6": np.nan,
        "max_seg6": np.nan,
        "best_len_m": np.nan,
        "best_tree_share": np.nan,
        "best_slope_pct": np.nan,
        "best_cross_200m": np.nan,
        "best_facility_m": np.nan,
        "best_s_safety": np.nan,
        "best_s_green": np.nan,
        "best_s_slope": np.nan,
    }

    if in_water:
        return {**base, "status": "in_water", **empty_metrics}
    if snap_m > MAX_SNAP_M:
        return {**base, "status": "snap_too_far", **empty_metrics}

    loops = running.generate_loops(
        g,
        lng,
        lat,
        target_m=TARGET_M,
        prefs=PREFS,
        max_candidates=MAX_CANDIDATES,
        origin=origin,
        origin_snap_m=snap_m,
    )
    if not loops:
        return {**base, "status": "no_loop", **empty_metrics}

    pref_scores = [float(x["score"]) for x in loops]
    seg6_scores = [float(x["mean_segment_score"]) for x in loops]
    top3_n = min(3, len(loops))
    best = loops[0]

    return {
        **base,
        "status": "ok",
        "n_loops": len(loops),
        "best_pref": round(pref_scores[0], 2),
        "top3_pref": round(float(np.mean(pref_scores[:top3_n])), 2),
        "worst_pref": round(pref_scores[-1], 2),
        "spread_pref": round(pref_scores[0] - pref_scores[-1], 2),
        "top3_spread_pref": round(pref_scores[0] - pref_scores[2], 2) if len(loops) >= 3 else np.nan,
        "best_seg6": round(seg6_scores[0], 2),
        "top3_seg6": round(float(np.mean(seg6_scores[:top3_n])), 2),
        "max_seg6": round(max(seg6_scores), 2),
        "best_len_m": float(best["length_m"]),
        "best_tree_share": float(best["tree_share"]),
        "best_slope_pct": float(best["slope_mean_pct"]),
        "best_cross_200m": float(best["cross_200m"]),
        "best_facility_m": float(best["facility_m"]),
        "best_s_safety": float(best["sub"]["s_safety"]),
        "best_s_green": float(best["sub"]["s_green"]),
        "best_s_slope": float(best["sub"]["s_slope"]),
    }


def _ring_label(dist_km: float) -> str:
    for lo, hi, label in zip(RING_EDGES[:-1], RING_EDGES[1:], RING_LABELS):
        if lo <= dist_km < hi:
            return label
    return RING_LABELS[-1]


def build_tasks() -> list[dict]:
    """加载全城 1,288 格并计算水体掩膜、市中心距离与方位。"""
    payload = json.loads(GRID_JSON.read_text(encoding="utf-8"))
    cells = payload["cells"]

    water_gdf = gpd.read_file(WATER_GEOJSON).to_crs(32650)
    water_union = unary_union(list(water_gdf.geometry)).buffer(-120.0)
    water_prep = prep(water_union)

    tr = Transformer.from_crs("EPSG:4326", "EPSG:32650", always_xy=True)
    cx, cy = tr.transform(CENTER_LNG, CENTER_LAT)
    lngs = np.array([c["lng"] for c in cells], dtype=float)
    lats = np.array([c["lat"] for c in cells], dtype=float)
    xs, ys = tr.transform(lngs, lats)

    tasks: list[dict] = []
    for c, x, y in zip(cells, xs, ys):
        row_s, col_s = str(c["id"]).lstrip("G").split("_")
        dx, dy = float(x - cx), float(y - cy)
        dist_km = math.hypot(dx, dy) / 1000.0
        in_water = bool(water_prep.contains(Point(float(x), float(y))))
        tasks.append(
            {
                **c,
                "row": int(row_s),
                "col": int(col_s),
                "dist_center_km": dist_km,
                "ring": _ring_label(dist_km),
                "sector": _sector_of(dx, dy),
                "in_water": in_water,
            }
        )
    return tasks


def _stats_dict(s: pd.Series) -> dict:
    s = s.dropna()
    if s.empty:
        return {"count": 0}
    return {
        "count": int(len(s)),
        "mean": round(float(s.mean()), 2),
        "median": round(float(s.median()), 2),
        "std": round(float(s.std(ddof=1)) if len(s) > 1 else 0.0, 2),
        "p10": round(float(s.quantile(0.10)), 2),
        "p25": round(float(s.quantile(0.25)), 2),
        "p75": round(float(s.quantile(0.75)), 2),
        "p90": round(float(s.quantile(0.90)), 2),
        "min": round(float(s.min()), 2),
        "max": round(float(s.max()), 2),
    }


def _neighbor_diffs(df_ok: pd.DataFrame) -> list[float]:
    lookup = {(int(r.row), int(r.col)): float(r.top3_pref) for r in df_ok.itertuples(index=False)}
    diffs: list[float] = []
    for (r, c), v in lookup.items():
        if (r + 1, c) in lookup:
            diffs.append(abs(v - lookup[(r + 1, c)]))
        if (r, c + 1) in lookup:
            diffs.append(abs(v - lookup[(r, c + 1)]))
    return diffs


def summarize(df: pd.DataFrame) -> dict:
    """汇总全城总览、圈层梯度、方位、方差分解、静态对比与旧 50 点对照。"""
    ok = df[df["status"] == "ok"].copy()
    land = df[df["status"] != "in_water"].copy()
    ok3 = ok[ok["n_loops"] >= 3].copy()

    # 1. 全城总览
    overview = {
        "total_cells": int(len(df)),
        "in_water_cells": int((df["status"] == "in_water").sum()),
        "snap_too_far_cells": int((df["status"] == "snap_too_far").sum()),
        "no_loop_cells": int((df["status"] == "no_loop").sum()),
        "valid_land_cells": int(len(land)),
        "ok_cells": int(len(ok)),
        "ok_rate_of_total": round(float(len(ok) / len(df)), 4),
        "ok_rate_of_land": round(float(len(ok) / max(len(land), 1)), 4),
        "ge3_loops_cells": int(len(ok3)),
        "ge3_rate_of_ok": round(float(len(ok3) / max(len(ok), 1)), 4),
        "top3_pref": _stats_dict(ok["top3_pref"]),
        "best_pref": _stats_dict(ok["best_pref"]),
        "top3_seg6": _stats_dict(ok["top3_seg6"]),
        "best_seg6": _stats_dict(ok["best_seg6"]),
    }

    # 2. 圈层梯度
    rings = []
    for label in RING_LABELS:
        sub = df[df["ring"] == label]
        sub_land = sub[sub["status"] != "in_water"]
        sub_ok = sub[sub["status"] == "ok"]
        rings.append(
            {
                "ring": label,
                "total_cells": int(len(sub)),
                "land_cells": int(len(sub_land)),
                "ok_cells": int(len(sub_ok)),
                "ok_rate_land": round(float(len(sub_ok) / max(len(sub_land), 1)), 4),
                "ge3_cells": int((sub_ok["n_loops"] >= 3).sum()),
                "top3_pref_median": round(float(sub_ok["top3_pref"].median()), 2) if len(sub_ok) else None,
                "top3_pref_p25": round(float(sub_ok["top3_pref"].quantile(0.25)), 2) if len(sub_ok) else None,
                "top3_pref_p75": round(float(sub_ok["top3_pref"].quantile(0.75)), 2) if len(sub_ok) else None,
                "top3_seg6_median": round(float(sub_ok["top3_seg6"].median()), 2) if len(sub_ok) else None,
                "grid_score_median": round(float(sub["grid_score"].median()), 2) if len(sub) else None,
                "best_tree_share_mean": round(float(sub_ok["best_tree_share"].mean()), 3) if len(sub_ok) else None,
                "best_slope_pct_mean": round(float(sub_ok["best_slope_pct"].mean()), 2) if len(sub_ok) else None,
                "best_facility_m_mean": round(float(sub_ok["best_facility_m"].mean()), 0) if len(sub_ok) else None,
                "best_cross_200m_mean": round(float(sub_ok["best_cross_200m"].mean()), 1) if len(sub_ok) else None,
            }
        )

    # 3. 方位对比（中心城区 <=15 km vs 近远郊 >15 km）
    sectors = {}
    for scope_name, mask in [
        ("core_15km", df["dist_center_km"] <= 15.0),
        ("outer_gt15km", df["dist_center_km"] > 15.0),
    ]:
        scope_rows = []
        for sec in DIRECTIONS:
            s_df = df[mask & (df["sector"] == sec)]
            s_land = s_df[s_df["status"] != "in_water"]
            s_ok = s_df[s_df["status"] == "ok"]
            scope_rows.append(
                {
                    "sector": sec,
                    "total_cells": int(len(s_df)),
                    "land_cells": int(len(s_land)),
                    "ok_cells": int(len(s_ok)),
                    "ok_rate_land": round(float(len(s_ok) / max(len(s_land), 1)), 4),
                    "top3_pref_median": round(float(s_ok["top3_pref"].median()), 2) if len(s_ok) else None,
                    "top3_seg6_median": round(float(s_ok["top3_seg6"].median()), 2) if len(s_ok) else None,
                }
            )
        sectors[scope_name] = scope_rows

    # 4. 空间方差分解
    variance = {}
    for scope_name, sub_ok in [
        ("citywide", ok),
        ("core_15km", ok[ok["dist_center_km"] <= 15.0]),
    ]:
        sub_ok3 = sub_ok[sub_ok["n_loops"] >= 3]
        nb_diffs = pd.Series(_neighbor_diffs(sub_ok))
        variance[scope_name] = {
            "n_ok": int(len(sub_ok)),
            "n_ge3": int(len(sub_ok3)),
            "same_origin_top3_spread_median": round(float(sub_ok3["top3_spread_pref"].median()), 2) if len(sub_ok3) else None,
            "same_origin_top3_spread_p90": round(float(sub_ok3["top3_spread_pref"].quantile(0.90)), 2) if len(sub_ok3) else None,
            "same_origin_all_spread_median": round(float(sub_ok3["spread_pref"].median()), 2) if len(sub_ok3) else None,
            "neighbor_2_5km_diff_pairs": int(len(nb_diffs)),
            "neighbor_2_5km_diff_median": round(float(nb_diffs.median()), 2) if len(nb_diffs) else None,
            "neighbor_2_5km_diff_p90": round(float(nb_diffs.quantile(0.90)), 2) if len(nb_diffs) else None,
            "p90_minus_p10": round(float(sub_ok["top3_pref"].quantile(0.90) - sub_ok["top3_pref"].quantile(0.10)), 2) if len(sub_ok) else None,
        }

    # 5. 静态网格分 vs 5 km 环线实测分
    sp_pref = spearmanr(ok["grid_score"], ok["top3_pref"])
    pe_pref = pearsonr(ok["grid_score"], ok["top3_pref"])
    sp_seg6 = spearmanr(ok["grid_score"], ok["top3_seg6"])
    pe_seg6 = pearsonr(ok["grid_score"], ok["top3_seg6"])

    hs = df[df["grid_is_hotspot"]]
    hs_ok = hs[hs["status"] == "ok"]
    hs_land = hs[hs["status"] != "in_water"]

    # 高静态分（>=70）但成环失败或实测偏好分 <55 的格子（孤岛/伪热点）
    pseudo = df[
        (df["grid_score"] >= 70.0)
        & (df["status"] != "in_water")
        & ((df["status"] != "ok") | (df["top3_pref"] < 55.0))
    ].sort_values("grid_score", ascending=False)

    # Top 20（稳定成环：n_loops>=3 且格内路网 >=5 km，避免单路孤点）与 Bottom 20（ok）
    stable_ok = ok[(ok["n_loops"] >= 3) & (ok["grid_len_m"] >= 5000.0)]
    top20 = stable_ok.sort_values(["top3_pref", "best_pref"], ascending=False).head(20)
    bot20 = ok.sort_values(["top3_pref", "best_pref"], ascending=True).head(20)

    cols_rank = [
        "id", "name", "dist_center_km", "ring", "status", "n_loops",
        "top3_pref", "best_pref", "top3_seg6", "grid_score",
        "grid_len_m", "best_tree_share", "best_facility_m",
    ]
    static_vs_loop = {
        "spearman_grid_vs_top3_pref": round(float(sp_pref.statistic), 4),
        "pearson_grid_vs_top3_pref": round(float(pe_pref.statistic), 4),
        "spearman_grid_vs_top3_seg6": round(float(sp_seg6.statistic), 4),
        "pearson_grid_vs_top3_seg6": round(float(pe_seg6.statistic), 4),
        "static_hotspots_total": int(len(hs)),
        "static_hotspots_land": int(len(hs_land)),
        "static_hotspots_ok": int(len(hs_ok)),
        "static_hotspots_ok_rate_land": round(float(len(hs_ok) / max(len(hs_land), 1)), 4),
        "static_hotspots_top3_pref_median": round(float(hs_ok["top3_pref"].median()), 2) if len(hs_ok) else None,
        "static_hotspots_top3_seg6_median": round(float(hs_ok["top3_seg6"].median()), 2) if len(hs_ok) else None,
        "pseudo_hotspot_count": int(len(pseudo)),
        "pseudo_hotspots_top10": pseudo[cols_rank].head(10).replace({np.nan: None}).to_dict("records"),
        "top20_stable": top20[cols_rank].replace({np.nan: None}).to_dict("records"),
        "bottom20_ok": bot20[cols_rank].replace({np.nan: None}).to_dict("records"),
    }

    # 6. 与原 50 点中心城区扫描对比
    x0, y0, x1, y1 = OLD50_BBOX
    in_old_box = ok[(ok["lng"].between(x0, x1)) & (ok["lat"].between(y0, y1))]
    old50_cmp = {
        "old50_box_ok_cells": int(len(in_old_box)),
        "old50_box_top3_pref_median": round(float(in_old_box["top3_pref"].median()), 2) if len(in_old_box) else None,
        "old50_box_top3_pref_min": round(float(in_old_box["top3_pref"].min()), 2) if len(in_old_box) else None,
        "old50_box_top3_pref_max": round(float(in_old_box["top3_pref"].max()), 2) if len(in_old_box) else None,
    }
    if OLD50_CSV.exists():
        old_df = pd.read_csv(OLD50_CSV, encoding="utf-8-sig")
        old50_cmp["old50_origins"] = int(len(old_df))
        old50_cmp["old50_top3_median"] = round(float(old_df["top3"].median()), 2)
        old50_cmp["old50_top3_min"] = round(float(old_df["top3"].min()), 2)
        old50_cmp["old50_top3_max"] = round(float(old_df["top3"].max()), 2)

    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "target_m": TARGET_M,
        "prefs": PREFS,
        "max_snap_m": MAX_SNAP_M,
        "overview": overview,
        "rings": rings,
        "sectors": sectors,
        "variance": variance,
        "static_vs_loop": static_vs_loop,
        "old50_comparison": old50_cmp,
    }


def write_geojson(df: pd.DataFrame, path: Path) -> None:
    """导出 WGS84 网格面 GeoJSON，便于 GIS 检查与叠图。"""
    features = []
    for r in df.itertuples(index=False):
        x0 = float(r.lng) - float(r.widthLng) / 2.0
        x1 = float(r.lng) + float(r.widthLng) / 2.0
        y0 = float(r.lat) - float(r.heightLat) / 2.0
        y1 = float(r.lat) + float(r.heightLat) / 2.0
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]],
                },
                "properties": {
                    "id": r.id,
                    "name": r.name,
                    "dist_center_km": float(r.dist_center_km),
                    "ring": r.ring,
                    "sector": r.sector,
                    "status": r.status,
                    "n_loops": int(r.n_loops),
                    "top3_pref": None if pd.isna(r.top3_pref) else float(r.top3_pref),
                    "best_pref": None if pd.isna(r.best_pref) else float(r.best_pref),
                    "top3_seg6": None if pd.isna(r.top3_seg6) else float(r.top3_seg6),
                    "grid_score": float(r.grid_score),
                    "grid_is_hotspot": bool(r.grid_is_hotspot),
                },
            }
        )
    path.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False),
        encoding="utf-8",
    )


def plot_maps(df: pd.DataFrame, summary: dict, geojson_path: Path) -> None:
    """绘制全城空间分布双联图与圈层梯度对比图。"""
    gdf = gpd.read_file(geojson_path).to_crs(32650)
    boundary = gpd.read_file(BOUNDARY_GEOJSON).to_crs(32650)

    cmap = LinearSegmentedColormap.from_list(
        "run_score", ["#E6EFE9", "#B4DBC4", "#6AB38E", "#2D7A5D", "#124837"]
    )
    vmin, vmax = 35.0, 80.0

    # --- 图 1：全市域 + 中心城区双联图 ---
    fig, (ax_city, ax_core) = plt.subplots(1, 2, figsize=(14.4, 7.2), dpi=200)
    core_box = gpd.GeoDataFrame(
        geometry=[box(114.15, 30.42, 114.52, 30.68)], crs=4326
    ).to_crs(32650)
    cx0, cy0, cx1, cy1 = core_box.total_bounds

    for ax, is_core in [(ax_city, False), (ax_core, True)]:
        boundary.boundary.plot(ax=ax, color="#9AA8A1", linewidth=0.9, zorder=1)
        water = gdf[gdf["status"] == "in_water"]
        noloop = gdf[gdf["status"].isin(["no_loop", "snap_too_far"])]
        ok_gdf = gdf[gdf["status"] == "ok"]

        if not water.empty:
            water.plot(ax=ax, color="#DCE9F2", edgecolor="#CFE0EC", linewidth=0.2, zorder=2)
        if not noloop.empty:
            noloop.plot(ax=ax, color="#EAECEB", edgecolor="#D8DEDC", linewidth=0.2, zorder=2)
        if not ok_gdf.empty:
            ok_gdf.plot(
                ax=ax,
                column="top3_pref",
                cmap=cmap,
                vmin=vmin,
                vmax=vmax,
                edgecolor="#FFFFFF",
                linewidth=0.25 if not is_core else 0.45,
                zorder=3,
            )

        if not is_core:
            core_box.boundary.plot(ax=ax, color="#C0762A", linewidth=1.3, linestyle="--", zorder=5)
            ax.set_title("武汉市全城 1,288 格 × 5 km 环线实测分布", fontsize=12.5, color="#1F2A26", pad=10)
        else:
            ax.set_xlim(cx0, cx1)
            ax.set_ylim(cy0, cy1)
            ax.set_title("中心城区放大（含原 50 点扫描范围）", fontsize=12.5, color="#1F2A26", pad=10)
            # 标注前 5 名稳定高分格
            top5 = pd.DataFrame(summary["static_vs_loop"]["top20_stable"][:6])
            if not top5.empty:
                pts = gpd.GeoDataFrame(
                    top5,
                    geometry=[Point(xy) for xy in zip(df.set_index("id").loc[top5["id"], "lng"], df.set_index("id").loc[top5["id"], "lat"])],
                    crs=4326,
                ).to_crs(32650)
                for idx_row, (r, pt) in enumerate(zip(top5.itertuples(index=False), pts.geometry), 1):
                    if cx0 <= pt.x <= cx1 and cy0 <= pt.y <= cy1:
                        ax.annotate(
                            f"#{idx_row} {r.name[:6]} {r.top3_pref:.1f}",
                            (pt.x, pt.y),
                            fontsize=7.8,
                            color="#133A2C",
                            fontweight="bold",
                            ha="center",
                            va="center",
                            bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="#2D7A5D", lw=0.6, alpha=0.88),
                            zorder=7,
                        )
            # 5 km 比例尺
            bx, by = cx0 + 0.06 * (cx1 - cx0), cy0 + 0.05 * (cy1 - cy0)
            ax.plot([bx, bx + 5000], [by, by], color="#1F2A26", linewidth=2.6, zorder=8)
            ax.text(bx + 2500, by + 0.018 * (cy1 - cy0), "5 km", ha="center", fontsize=8.5, color="#1F2A26")

        ax.set_aspect("equal", adjustable="box")
        ax.set_axis_off()

    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(vmin=vmin, vmax=vmax))
    sm._A = []
    cbar = fig.colorbar(sm, ax=[ax_city, ax_core], fraction=0.022, pad=0.02, shrink=0.78)
    cbar.set_label("5 km 环线前 3 条偏好均分（top3_pref）", fontsize=9.5, color="#1F2A26")

    legend_items = [
        Patch(facecolor="#EAECEB", edgecolor="#D8DEDC", label="不可成环 / 路网距格心 >1 km"),
        Patch(facecolor="#DCE9F2", edgecolor="#CFE0EC", label="江河湖泊水体格"),
    ]
    ax_city.legend(handles=legend_items, loc="lower left", fontsize=8.5, frameon=True, facecolor="white", edgecolor="#DDE6E0")

    ov = summary["overview"]
    fig.suptitle(
        f"武汉全城 5 km 环线空间实测（有效陆地 {ov['valid_land_cells']:,} 格中 {ov['ok_cells']:,} 格成环，成环率 {ov['ok_rate_of_land']:.1%}；全城中位 {ov['top3_pref']['median']} 分）",
        fontsize=13.5,
        color="#1F2A26",
        y=0.97,
    )
    fig.savefig(OUT_DIR / "fig_citywide_5km.png", facecolor="white", bbox_inches="tight")
    plt.close(fig)

    # --- 图 2：圈层梯度 + 静态 vs 实测散点 ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.4), dpi=200)

    ring_df = pd.DataFrame(summary["rings"])
    short_labels = ["0-8 km\n核心圈", "8-15 km\n中心外围", "15-25 km\n近郊圈", "25-45 km\n远郊圈", ">45 km\n远郊边缘"]
    x_pos = np.arange(len(ring_df))

    ax1_r = ax1.twinx()
    bars = ax1.bar(x_pos, ring_df["ok_rate_land"] * 100.0, width=0.52, color="#CFE4D8", edgecolor="#8ABFA3", label="陆地成环率 (%)")
    ax1.set_ylim(0, 112)
    ax1.set_ylabel("5 km 环线成环率 (%)", color="#2D7A5D", fontsize=10)
    for b, v in zip(bars, ring_df["ok_rate_land"] * 100.0):
        ax1.text(b.get_x() + b.get_width() / 2, v + 2.0, f"{v:.1f}%", ha="center", va="bottom", fontsize=8.5, color="#2D7A5D")

    ax1_r.plot(x_pos, ring_df["top3_pref_median"], marker="o", color="#154C3B", linewidth=2.2, label="环线偏好分中位 (top3_pref)")
    ax1_r.fill_between(x_pos, ring_df["top3_pref_p25"], ring_df["top3_pref_p75"], color="#154C3B", alpha=0.14)
    ax1_r.plot(x_pos, ring_df["top3_seg6_median"], marker="s", linestyle="--", color="#C0762A", linewidth=1.8, label="环线六维分中位 (top3_seg6)")
    ax1_r.set_ylim(35, 88)
    ax1_r.set_ylabel("环线得分（分）", color="#1F2A26", fontsize=10)
    ax1.set_xticks(x_pos)
    ax1.set_xticklabels(short_labels, fontsize=9)
    ax1.set_title("距市中心圈层梯度：成环率与得分变化", fontsize=11.5, color="#1F2A26", pad=10)
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1_r.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="lower left", fontsize=8.2, frameon=True, facecolor="white")

    ok = df[df["status"] == "ok"]
    core_ok = ok[ok["dist_center_km"] <= 15.0]
    outer_ok = ok[ok["dist_center_km"] > 15.0]
    ax2.scatter(outer_ok["grid_score"], outer_ok["top3_pref"], s=18, alpha=0.55, color="#7AA694", label=f"近远郊 >15 km（n={len(outer_ok)}）")
    ax2.scatter(core_ok["grid_score"], core_ok["top3_pref"], s=24, alpha=0.80, color="#154C3B", label=f"中心城区 ≤15 km（n={len(core_ok)}）")
    ax2.plot([25, 85], [25, 85], linestyle=":", color="#8A9A93", linewidth=1.2, label="y = x 参考线")
    sv = summary["static_vs_loop"]
    ax2.text(
        0.04, 0.94,
        f"Spearman ρ = {sv['spearman_grid_vs_top3_pref']:.3f}\nPearson r = {sv['pearson_grid_vs_top3_pref']:.3f}",
        transform=ax2.transAxes, va="top", fontsize=9,
        bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#DDE6E0", alpha=0.9),
    )
    ax2.set_xlabel("静态网格综合分（grid_score，格内前 30% 路段）", fontsize=9.5)
    ax2.set_ylabel("5 km 环线实测偏好分（top3_pref）", fontsize=9.5)
    ax2.set_title("静态路段热点分 vs 5 km 环线实测分", fontsize=11.5, color="#1F2A26", pad=10)
    ax2.legend(loc="lower right", fontsize=8.5, frameon=True, facecolor="white")
    ax2.grid(alpha=0.22, linestyle="--")

    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig_citywide_gradient.png", facecolor="white", bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description="武汉全城 1,288 格 × 5 km 环线空间扫描")
    ap.add_argument("--workers", type=int, default=8, help="并行进程数（默认 8）")
    ap.add_argument("--plot-only", action="store_true", help="仅基于已有结果重算汇总与重绘图")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / "citywide_loops_5km.csv"
    geo_path = OUT_DIR / "citywide_loops_5km.geojson"
    sum_path = OUT_DIR / "citywide_summary.json"

    if args.plot_only:
        df = pd.read_csv(csv_path, encoding="utf-8-sig")
    else:
        t0 = time.perf_counter()
        tasks = build_tasks()
        print(f"[scan] 全城网格 {len(tasks):,} 格，水体格 {sum(t['in_water'] for t in tasks)} 格，workers={args.workers}")
        if args.workers <= 1:
            _init_worker()
            rows = [_scan_one(t) for t in tasks]
        else:
            with ProcessPoolExecutor(max_workers=args.workers, initializer=_init_worker) as ex:
                rows = list(ex.map(_scan_one, tasks, chunksize=16))
        df = pd.DataFrame(rows)
        df.to_csv(csv_path, index=False, encoding="utf-8-sig")
        write_geojson(df, geo_path)
        print(f"[scan] 扫描完成，耗时 {time.perf_counter() - t0:.1f} s → {csv_path}")

    summary = summarize(df)
    sum_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    plot_maps(df, summary, geo_path)

    ov = summary["overview"]
    print(
        f"[summary] 总格 {ov['total_cells']} | 水体 {ov['in_water_cells']} | "
        f"吸附超距 {ov['snap_too_far_cells']} | 无环 {ov['no_loop_cells']} | "
        f"成环 {ov['ok_cells']}/{ov['valid_land_cells']} ({ov['ok_rate_of_land']:.1%})"
    )
    print(
        f"[scores] top3_pref 中位 {ov['top3_pref']['median']} "
        f"(P10={ov['top3_pref']['p10']}, P90={ov['top3_pref']['p90']}, "
        f"max={ov['top3_pref']['max']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
