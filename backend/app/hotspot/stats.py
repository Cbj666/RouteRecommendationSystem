# -*- coding: utf-8 -*-
"""热点统计、簇识别与交叉校验。

所属模块：热点分析·统计层。

本模块输入已经聚合好的网格 GeoDataFrame，输出带有 Gi* 统计量、热点标记、
热点簇和排名结果的表。它不负责读文件或写文件，也不依赖 API。
"""
from __future__ import annotations

import math

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.stats import norm, spearmanr

from .config import HotspotParams, nearest_place


def _bh_qvalues(p_values: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg q 值；NaN 保持 NaN。"""
    p = np.asarray(p_values, dtype=float)
    q = np.full(p.shape, np.nan, dtype=float)
    valid = np.isfinite(p)
    if not valid.any():
        return q
    indices = np.flatnonzero(valid)
    ordered = indices[np.argsort(p[valid])]
    m = len(ordered)
    adjusted = p[ordered] * m / np.arange(1, m + 1)
    adjusted = np.minimum.accumulate(adjusted[::-1])[::-1]
    q[ordered] = np.minimum(adjusted, 1.0)
    return q


def add_gi_star(cells: gpd.GeoDataFrame, params: HotspotParams) -> gpd.GeoDataFrame:
    """给网格增加 Gi* z 值、p/q 值和热点标记。

    使用二元权重：焦点格自身 + 周围 8 个格（Queen 邻接）。Gi* 的 z 值
    高表示“高值在局部扎堆”，不是“该格绝对分数最高”。边缘格邻居不足
    ``min_neighbor_count`` 时 z 为空，避免把边界效应误判为热点。
    """
    out = cells.copy()
    if out.empty:
        for column in ("neighbor_count", "z_score", "p_value", "q_value", "is_hotspot"):
            out[column] = pd.Series(dtype="float64" if column != "is_hotspot" else "bool")
        return out

    positions = {
        (int(ix), int(iy)): pos
        for pos, (ix, iy) in enumerate(zip(out["ix"], out["iy"]))
    }
    values = out["score"].to_numpy(dtype=float)
    n = len(values)
    mean = float(np.nanmean(values))
    variance = float(np.nanmean(values * values) - mean * mean)
    std = math.sqrt(max(variance, 0.0))
    z = np.full(n, np.nan, dtype=float)
    neighbor_count = np.zeros(n, dtype=int)

    if n >= 2 and std > 0:
        for pos, (ix, iy) in enumerate(zip(out["ix"], out["iy"])):
            neighbors = []
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    hit = positions.get((int(ix) + dx, int(iy) + dy))
                    if hit is not None:
                        neighbors.append(hit)
            neighbor_count[pos] = len(neighbors) - 1
            if neighbor_count[pos] < params.min_neighbor_count:
                continue
            w_sum = float(len(neighbors))
            # 二元权重时 Σw = Σw²；焦点格包含在 neighbors 中。
            numerator = float(values[neighbors].sum()) - mean * w_sum
            denominator = std * math.sqrt(
                max((n * w_sum - w_sum * w_sum) / (n - 1), 0.0)
            )
            if denominator > 0:
                z[pos] = numerator / denominator

    p = norm.sf(z)
    q = _bh_qvalues(p)
    out["neighbor_count"] = neighbor_count
    out["z_score"] = z
    out["p_value"] = p
    out["q_value"] = q
    hotspot = np.isfinite(z) & (z > params.z_threshold)
    if params.fdr_alpha is not None:
        hotspot &= np.isfinite(q) & (q <= params.fdr_alpha)
    out["is_hotspot"] = hotspot
    return out


def label_clusters(
    cells: gpd.GeoDataFrame,
    params: HotspotParams,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """把相邻热点格合并成簇，返回（带簇字段的格表，簇表）。

    噪声格（簇内少于 ``min_cluster_cells``）保留在格表中但不分配 cluster_id，
    避免地图上出现只有一格的热点。
    """
    out = cells.copy()
    out["cluster_id"] = pd.Series(pd.NA, index=out.index, dtype="object")
    out["cluster_name"] = pd.Series(pd.NA, index=out.index, dtype="object")
    if out.empty or "is_hotspot" not in out.columns:
        return out, _empty_clusters()

    positions = {
        (int(ix), int(iy)): pos
        for pos, (ix, iy) in enumerate(zip(out["ix"], out["iy"]))
    }
    hot_positions = set(np.flatnonzero(out["is_hotspot"].to_numpy(dtype=bool)))
    components: list[list[int]] = []
    seen: set[int] = set()
    for start in sorted(hot_positions):
        if start in seen:
            continue
        stack = [start]
        component = []
        seen.add(start)
        while stack:
            pos = stack.pop()
            component.append(pos)
            ix, iy = int(out["ix"].iloc[pos]), int(out["iy"].iloc[pos])
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    neighbor = positions.get((ix + dx, iy + dy))
                    if neighbor is not None and neighbor in hot_positions and neighbor not in seen:
                        seen.add(neighbor)
                        stack.append(neighbor)
        if len(component) >= params.min_cluster_cells:
            components.append(component)

    if not components:
        return out, _empty_clusters()

    records = []
    for component in components:
        sub = out.iloc[component]
        lengths = sub["len_m"].to_numpy(dtype=float)
        total_length = float(lengths.sum())
        if total_length > 0:
            lng = float(np.average(sub["center_lng"], weights=lengths))
            lat = float(np.average(sub["center_lat"], weights=lengths))
        else:
            lng = float(sub["center_lng"].mean())
            lat = float(sub["center_lat"].mean())
        place = nearest_place(lng, lat, params.landmark_max_km)
        if "road_len_m" in sub.columns and sub["road_len_m"].notna().any():
            road_row = sub.loc[sub["road_len_m"].idxmax()]
            road = str(road_row["road_name"]) if pd.notna(road_row["road_name"]) else "未命名道路"
        else:
            road = "未命名道路"
        display_name = f"{place} · {road}"
        records.append(
            {
                "name": display_name,
                "place_name": place,
                "road_name": road,
                "mean_score": float(sub["score"].mean()),
                "max_score": float(sub["score"].max()),
                "cell_count": int(len(sub)),
                "len_m": total_length,
                "z_max": float(sub["z_score"].max()),
                "center_lng": lng,
                "center_lat": lat,
                "geometry": sub.geometry.union_all(),
                "_indices": component,
            }
        )

    records.sort(key=lambda item: (-item["mean_score"], -item["len_m"]))
    used_names: dict[str, int] = {}
    for number, record in enumerate(records, start=1):
        base_name = record["name"]
        count = used_names.get(base_name, 0) + 1
        used_names[base_name] = count
        name = base_name if count == 1 else f"{base_name}·{count}"
        cluster_id = f"C{number:02d}"
        record["cluster_id"] = cluster_id
        record["cluster_name"] = name
        for pos in record["_indices"]:
            out.iloc[pos, out.columns.get_loc("cluster_id")] = cluster_id
            out.iloc[pos, out.columns.get_loc("cluster_name")] = name

    cluster_gdf = gpd.GeoDataFrame(
        [
            {key: value for key, value in record.items() if key != "_indices"}
            for record in records
        ],
        geometry="geometry",
        crs=out.crs,
    )
    return out, cluster_gdf


def _empty_clusters() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {
            "cluster_id": [], "cluster_name": [], "mean_score": [], "max_score": [],
            "cell_count": [], "len_m": [], "z_max": [], "place_name": [],
            "road_name": [], "center_lng": [],
            "center_lat": [], "geometry": [],
        },
        geometry="geometry",
        crs="EPSG:4326",
    )


def rank_top(cells: gpd.GeoDataFrame, limit: int) -> list[dict]:
    """返回参与排名的前 N 个格；未达到样本门槛的格永远不进入榜单。"""
    if cells.empty:
        return []
    eligible = cells.loc[cells["eligible"]].sort_values(
        ["score", "len_m"], ascending=False
    ).head(limit)
    columns = [
        "cell_id", "score", "grade", "rank", "percentile", "n_seg", "len_m",
        "place_name", "road_name",
        "s_safety", "s_green", "s_slope", "s_cross", "s_fac", "s_air",
        "is_hotspot", "cluster_id", "cluster_name", "center_lng", "center_lat",
    ]
    rows = []
    for item in eligible[columns].to_dict(orient="records"):
        row = {}
        for key, value in item.items():
            if isinstance(value, (np.integer, np.floating)):
                value = value.item()
            row[key] = None if isinstance(value, float) and math.isnan(value) else value
        rows.append(row)
    return rows


def _top_overlap(a: pd.Series, b: pd.Series, n: int) -> float:
    top_a = set(a.sort_values(ascending=False).head(n).index)
    top_b = set(b.sort_values(ascending=False).head(n).index)
    return len(top_a & top_b) / max(1, min(n, len(top_a), len(top_b)))


def compare_weighting(cells: gpd.GeoDataFrame, n: int = 20) -> dict:
    """长度加权 vs 简单平均：前 N 重合度和 Spearman。"""
    if cells.empty:
        return {"available": False, "reason": "没有网格"}
    eligible = cells.loc[cells["eligible"]].copy()
    if len(eligible) < 2:
        return {"available": False, "reason": "有效格不足"}
    rho = spearmanr(eligible["score"], eligible["score_simple"]).statistic
    return {
        "available": True,
        "spearman": None if not np.isfinite(rho) else round(float(rho), 4),
        "top_n_overlap": round(_top_overlap(eligible["score"], eligible["score_simple"], n), 4),
        "n": int(len(eligible)),
    }


def map_scores_to_base(base: gpd.GeoDataFrame, other: gpd.GeoDataFrame) -> np.ndarray:
    """把另一尺度的格分映射到基准格格心；用于跨尺度秩相关。"""
    if base.empty or other.empty:
        return np.full(len(base), np.nan, dtype=float)
    points = gpd.GeoDataFrame(
        {"_base_pos": np.arange(len(base))},
        geometry=base.geometry.representative_point(),
        crs=base.crs,
    )
    joined = gpd.sjoin(
        points,
        other[["score", "geometry"]],
        how="left",
        predicate="within",
    )
    if joined.empty:
        return np.full(len(base), np.nan, dtype=float)
    joined = joined.drop_duplicates("_base_pos").set_index("_base_pos")
    result = np.full(len(base), np.nan, dtype=float)
    result[joined.index.to_numpy()] = joined["score"].to_numpy(dtype=float)
    return result


def compare_scales(base: gpd.GeoDataFrame, other: gpd.GeoDataFrame, n: int = 100) -> dict:
    """基准网格与另一尺度的前 N 重合度和秩相关。"""
    if base.empty or other.empty:
        return {"available": False, "reason": "缺少网格"}
    mapped = map_scores_to_base(base, other)
    valid = base["eligible"].to_numpy(dtype=bool) & np.isfinite(mapped)
    if valid.sum() < 2:
        return {"available": False, "reason": "可匹配格不足"}
    base_score = base.loc[valid, "score"].to_numpy(dtype=float)
    other_score = mapped[valid]
    rho = spearmanr(base_score, other_score).statistic
    base_order = np.argsort(-base_score)[:n]
    other_order = np.argsort(-other_score)[:n]
    overlap = len(set(base_order.tolist()) & set(other_order.tolist())) / max(1, min(n, len(base_order)))
    return {
        "available": True,
        "spearman": None if not np.isfinite(rho) else round(float(rho), 4),
        "top_n_overlap": round(float(overlap), 4),
        "n": int(valid.sum()),
    }


def compare_legacy(
    cells: gpd.GeoDataFrame,
    legacy: pd.DataFrame,
    n: int = 20,
) -> dict:
    """把旧 50 点环线扫描的 top3 分数与所在格分做秩相关。"""
    if cells.empty or legacy is None or legacy.empty:
        return {"available": False, "reason": "缺少旧热点结果"}
    needed = {"lng", "lat"}
    if not needed.issubset(legacy.columns):
        return {"available": False, "reason": "旧热点结果缺少 lng/lat"}
    score_column = "top3_jitter" if "top3_jitter" in legacy.columns else "top3"
    if score_column not in legacy.columns:
        return {"available": False, "reason": "旧热点结果缺少评分列"}

    points = gpd.GeoDataFrame(
        legacy[["lng", "lat", score_column]].copy(),
        geometry=gpd.points_from_xy(legacy["lng"], legacy["lat"]),
        crs="EPSG:4326",
    )
    joined = gpd.sjoin(points, cells[["cell_id", "score", "geometry"]], how="inner", predicate="within")
    if len(joined) < 2:
        return {"available": False, "reason": "旧热点点未能匹配网格"}
    rho = spearmanr(joined[score_column], joined["score"]).statistic
    return {
        "available": True,
        "points_matched": int(len(joined)),
        "spearman": None if not np.isfinite(rho) else round(float(rho), 4),
        "top_n_overlap": round(
            _top_overlap(
                joined.set_index("cell_id")["score"],
                joined.set_index("cell_id")[score_column],
                n,
            ),
            4,
        ),
    }
