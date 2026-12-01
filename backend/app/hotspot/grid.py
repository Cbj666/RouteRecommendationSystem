# -*- coding: utf-8 -*-
"""路段 → 网格聚合。

所属模块：热点分析·网格层。

职责单一：把 ``segments.gpkg`` 中的路段按中点落格，并用路段长度加权汇总
评分、六维子分、样本长度和高分路段占比。本模块不计算 Gi*、不做文件名
约定，也不写文件，方便独立测试和替换网格规则。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import box
from scipy.spatial import cKDTree

from .config import (
    SUB_COLUMNS,
    SUB_DIMENSIONS,
    HotspotParams,
    grade_of,
    nearest_place,
)


def _ensure_metric(gdf: gpd.GeoDataFrame, crs: str) -> gpd.GeoDataFrame:
    if gdf.crs is None:
        raise ValueError("路段表缺少 CRS，无法进行米制网格聚合")
    if str(gdf.crs) != str(crs):
        return gdf.to_crs(crs)
    return gdf


def _score_values(gdf: pd.DataFrame, params: HotspotParams) -> np.ndarray:
    if params.score_weights is None:
        if "score" not in gdf.columns:
            raise ValueError("路段表缺少 score 字段")
        return pd.to_numeric(gdf["score"], errors="coerce").to_numpy(dtype=float)

    weights = {k: float(v) for k, v in params.score_weights.items()}
    total = sum(weights.values())
    missing = [f"s_{k}" for k in weights if f"s_{k}" not in gdf.columns]
    if missing:
        raise ValueError(f"路段表缺少评分字段：{missing}")
    values = np.zeros(len(gdf), dtype=float)
    for key, weight in weights.items():
        values += (
            pd.to_numeric(gdf[f"s_{key}"], errors="coerce").to_numpy(dtype=float)
            * weight
            / total
        )
    return values


def _midpoints(metric: gpd.GeoDataFrame) -> gpd.GeoSeries:
    """取路段中点；对空几何用代表点兜底，保持索引对齐。"""
    mid = metric.geometry.interpolate(0.5, normalized=True)
    empty = mid.isna() | mid.is_empty
    if empty.any():
        mid = mid.copy()
        mid.loc[empty] = metric.geometry.loc[empty].representative_point()
    return mid


def build_grid(
    segments: gpd.GeoDataFrame,
    params: HotspotParams,
    *,
    grid_size_m: int | None = None,
    boundary_only: bool = True,
) -> gpd.GeoDataFrame:
    """把路段聚合为网格 GeoDataFrame（输出 CRS 为 WGS84）。

    关键口径：
    - 路段按**几何中点**落格，避免一条跨格长路段被重复计入；
    - 格分为路段 ``score`` 的**长度加权平均**；
    - 只有 ``len_m >= min_cell_length_m`` 的格参与排名；
    - 网格锚定在 EPSG:32650 原点，``floor(x / size)``、``floor(y / size)``，
      保证重复运行得到稳定 cell_id。
    """
    size = int(grid_size_m or params.grid_size_m)
    if size <= 0:
        raise ValueError("grid_size_m 必须大于 0")
    if segments.empty:
        return _empty_grid(params)

    gdf = segments.copy()
    if boundary_only and "in_boundary" in gdf.columns:
        flag = pd.to_numeric(gdf["in_boundary"], errors="coerce").fillna(0)
        gdf = gdf.loc[flag.astype(int) == 1]

    length = pd.to_numeric(gdf["length_m"], errors="coerce")
    score = _score_values(gdf, params)
    valid = (
        gdf.geometry.notna()
        & ~gdf.geometry.is_empty
        & np.isfinite(length.to_numpy(dtype=float))
        & (length.to_numpy(dtype=float) > 0)
        & np.isfinite(score)
    )
    if not valid.any():
        return _empty_grid(params)

    gdf = gdf.loc[valid].copy()
    length = length.loc[valid].to_numpy(dtype=float)
    score = score[valid.to_numpy()]
    metric = _ensure_metric(gdf, params.metric_crs)
    mid = _midpoints(metric)
    ix = np.floor(mid.x.to_numpy() / size).astype(np.int64)
    iy = np.floor(mid.y.to_numpy() / size).astype(np.int64)

    frame = pd.DataFrame(
        {
            "ix": ix,
            "iy": iy,
            "length_m": length,
            "score": score,
            "road_name": (
                gdf["name"].fillna("").astype(str).str.strip().replace("", "未命名道路")
                if "name" in gdf.columns
                else pd.Series("未命名道路", index=gdf.index)
            ).to_numpy(),
            "road_len_m": length,
            "w_score": score * length,
            "w_high": np.where(score >= params.high_score_threshold, length, 0.0),
        }
    )
    for column, dimension in zip(SUB_COLUMNS, SUB_DIMENSIONS):
        values = pd.to_numeric(metric[column], errors="coerce").to_numpy(dtype=float)
        values = np.where(np.isfinite(values), values, 0.0)
        frame[f"w_{dimension}"] = values * length

    grouped = frame.groupby(["ix", "iy"], sort=True)
    agg = grouped.agg(
        n_seg=("length_m", "size"),
        len_m=("length_m", "sum"),
        w_score=("w_score", "sum"),
        w_high=("w_high", "sum"),
        **{f"w_{dimension}": (f"w_{dimension}", "sum") for dimension in SUB_DIMENSIONS},
    ).reset_index()

    agg["score"] = agg["w_score"] / agg["len_m"]
    agg["score_simple"] = grouped["score"].mean().to_numpy()
    agg["high_score_len_share"] = agg["w_high"] / agg["len_m"]
    all_longest = (
        frame.sort_values(["ix", "iy", "road_len_m"], ascending=[True, True, False])
        .drop_duplicates(["ix", "iy"])[["ix", "iy", "road_name", "road_len_m"]]
    )
    named_longest = (
        frame.loc[frame["road_name"] != "未命名道路"]
        .sort_values(["ix", "iy", "road_len_m"], ascending=[True, True, False])
        .drop_duplicates(["ix", "iy"])[["ix", "iy", "road_name", "road_len_m"]]
    )
    longest = all_longest.merge(
        named_longest, on=["ix", "iy"], how="left", suffixes=("_all", "_named")
    )
    longest["road_name"] = longest["road_name_named"].fillna(longest["road_name_all"])
    longest["road_len_m"] = longest["road_len_m_named"].fillna(longest["road_len_m_all"])
    agg = agg.merge(
        longest[["ix", "iy", "road_name", "road_len_m"]], on=["ix", "iy"], how="left"
    )
    # 格内没有命名路段时，用 3 km 内最近命名道路兜底；再远就保留“未命名道路”。
    named = frame["road_name"].to_numpy() != "未命名道路"
    if named.any():
        named_xy = np.column_stack(
            [mid.x.to_numpy()[named], mid.y.to_numpy()[named]]
        )
        named_names = frame.loc[named, "road_name"].to_numpy()
        tree = cKDTree(named_xy)
        missing = agg["road_name"].to_numpy() == "未命名道路"
        for pos in np.flatnonzero(missing):
            ix, iy = int(agg.iloc[pos]["ix"]), int(agg.iloc[pos]["iy"])
            distance, named_pos = tree.query(
                [(ix + 0.5) * size, (iy + 0.5) * size], k=1
            )
            if distance <= params.road_fallback_max_m:
                agg.iloc[pos, agg.columns.get_loc("road_name")] = named_names[named_pos]
    for dimension in SUB_DIMENSIONS:
        agg[f"s_{dimension}"] = agg[f"w_{dimension}"] / agg["len_m"]

    agg["grade"] = agg["score"].map(grade_of)
    agg["eligible"] = agg["len_m"] >= params.min_cell_length_m
    agg["rank"] = pd.Series(pd.NA, index=agg.index, dtype="Int64")
    eligible_index = agg.loc[agg["eligible"]].sort_values(
        ["score", "len_m"], ascending=False
    ).index
    count = len(eligible_index)
    agg.loc[eligible_index, "rank"] = pd.Series(
        np.arange(1, count + 1), index=eligible_index, dtype="Int64"
    )
    agg["percentile"] = pd.Series(pd.NA, index=agg.index, dtype="Float64")
    agg.loc[eligible_index, "percentile"] = pd.Series(
        (count - np.arange(count)) / max(1, count) * 100.0,
        index=eligible_index,
        dtype="Float64",
    )
    agg["percentile"] = agg["percentile"].round(2)

    geometry = [
        box(row.ix * size, row.iy * size, (row.ix + 1) * size, (row.iy + 1) * size)
        for row in agg.itertuples(index=False)
    ]
    cells = gpd.GeoDataFrame(agg, geometry=geometry, crs=params.metric_crs)
    cells["cell_id"] = [
        f"H{size}_{int(ix)}_{int(iy)}" for ix, iy in zip(cells["ix"], cells["iy"])
    ]

    metric_centers = cells.geometry.centroid
    centers = gpd.GeoSeries(metric_centers, crs=params.metric_crs).to_crs(params.output_crs)
    cells["center_lng"] = centers.x.to_numpy()
    cells["center_lat"] = centers.y.to_numpy()
    cells["place_name"] = [
        nearest_place(float(lng), float(lat), params.landmark_max_km)
        for lng, lat in zip(cells["center_lng"], cells["center_lat"])
    ]
    return cells.to_crs(params.output_crs)


def _empty_grid(params: HotspotParams) -> gpd.GeoDataFrame:
    columns = [
        "ix", "iy", "n_seg", "len_m", "score", "score_simple",
        "high_score_len_share", *SUB_COLUMNS, "grade", "eligible", "rank",
        "percentile", "road_name", "road_len_m", "place_name",
        "cell_id", "center_lng", "center_lat", "geometry",
    ]
    return gpd.GeoDataFrame({column: [] for column in columns}, crs=params.output_crs)
