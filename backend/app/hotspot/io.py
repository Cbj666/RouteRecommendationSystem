# -*- coding: utf-8 -*-
"""热点分析的数据读取与产物写出。

所属模块：热点分析·I/O 层。

避免把文件格式、编码和路径写死在计算函数里：``grid``/``stats`` 只处理
GeoDataFrame，本模块负责 GeoPackage/CSV/GeoJSON/JSON 的边界。
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import mapping

from .. import paths
from .config import SUB_COLUMNS


def load_segments(path: Path | None = None) -> gpd.GeoDataFrame:
    """读取评分路段；只读冻结数据，不在本层做筛选。"""
    source = path or paths.SEGMENTS
    if not source.exists():
        raise FileNotFoundError(f"评分路段不存在：{source}")
    return gpd.read_file(source, layer="segments")


def load_legacy_hotspots(path: Path | None = None) -> pd.DataFrame | None:
    """读取旧 50 点热点结果；缺失时返回 None，让校验优雅降级。"""
    source = path or paths.HOTSPOT_LEGACY
    if not source.exists():
        return None
    return pd.read_csv(source, encoding="utf-8-sig")


def _clean_scalar(value: Any) -> Any:
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is pd.NA or value is pd.NaT:
        return None
    return value


def _properties(row: pd.Series, columns: list[str]) -> dict:
    return {column: _clean_scalar(row[column]) for column in columns}


def cells_to_feature_collection(cells: gpd.GeoDataFrame) -> dict:
    """网格 → GeoJSON FeatureCollection（属性名保持 snake_case）。"""
    columns = [
        "cell_id", "ix", "iy", "score", "score_simple", "grade", "rank",
        "percentile", "n_seg", "len_m", "eligible", "high_score_len_share",
        "place_name", "road_name", "road_len_m",
        *SUB_COLUMNS, "neighbor_count", "z_score", "p_value", "q_value",
        "is_hotspot", "cluster_id", "cluster_name", "center_lng", "center_lat",
    ]
    columns = [column for column in columns if column in cells.columns]
    features = []
    for _, row in cells.iterrows():
        if row.geometry is None or row.geometry.is_empty:
            continue
        features.append(
            {
                "type": "Feature",
                "properties": _properties(row, columns),
                "geometry": mapping(row.geometry),
            }
        )
    return {"type": "FeatureCollection", "features": features}


def clusters_to_feature_collection(clusters: gpd.GeoDataFrame) -> dict:
    columns = [
        "cluster_id", "cluster_name", "mean_score", "max_score", "cell_count",
        "len_m", "z_max", "place_name", "road_name", "center_lng", "center_lat",
    ]
    features = []
    for _, row in clusters.iterrows():
        if row.geometry is None or row.geometry.is_empty:
            continue
        features.append(
            {
                "type": "Feature",
                "properties": _properties(row, columns),
                "geometry": mapping(row.geometry),
            }
        )
    return {"type": "FeatureCollection", "features": features}


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default),
        encoding="utf-8",
    )


def _json_default(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"不可序列化的类型：{type(value)!r}")


def write_outputs(result, output_dir: Path | None = None) -> Path:
    """写出任务书约定的五个核心产物，并额外保留 CSV 便于复算。"""
    target = Path(output_dir or result.output_dir or paths.HOTSPOT_OUTPUT)
    target.mkdir(parents=True, exist_ok=True)

    for size in result.params.grid_sizes_m:
        cells = result.grids[size]
        _write_json(target / f"grid_{size}m.geojson", cells_to_feature_collection(cells))
        csv_columns = [
            column for column in cells.columns
            if column != "geometry" and not str(column).startswith("w_")
        ]
        cells[csv_columns].to_csv(
            target / f"grid_{size}m.csv", index=False, encoding="utf-8-sig"
        )

    hotspot_files = []
    for size in result.params.grid_sizes_m:
        clusters = result.clusters_by_size.get(size, result.clusters)
        filename = (
            "hotspots.geojson"
            if size == result.params.grid_size_m
            else f"hotspots_{size}m.geojson"
        )
        _write_json(target / filename, clusters_to_feature_collection(clusters))
        hotspot_files.append(filename)
    _write_json(target / "top20.json", result.top)
    try:
        relative_target = target.resolve().relative_to(paths.PROJECT).as_posix()
    except (ValueError, OSError):
        relative_target = str(target)
    result.summary["outputs"] = {
        "directory": relative_target,
        "grids": [f"grid_{size}m.geojson" for size in result.params.grid_sizes_m],
        "hotspots": hotspot_files,
        "top": "top20.json",
        "summary": "summary.json",
    }
    _write_json(target / "summary.json", result.summary)
    result.output_dir = target
    return target
