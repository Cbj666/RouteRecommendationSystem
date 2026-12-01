# -*- coding: utf-8 -*-
"""热点分析编排层。

所属模块：热点分析·应用服务层。

把数据读取、网格聚合、Gi*、热点簇、TopN、交叉校验和产物写出串成一次
可复现的分析。API、CLI 或测试都可以调用 ``run_analysis``，不需要复制
流程代码。
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np

from .. import paths
from .config import HotspotParams
from .grid import build_grid
from .io import load_legacy_hotspots, load_segments, write_outputs
from .loop_validation import validate_cluster_loops
from .models import HotspotResult
from .stats import (
    add_gi_star,
    compare_legacy,
    compare_scales,
    compare_weighting,
    label_clusters,
    rank_top,
)


def _relative(path: Path | str) -> str:
    """产物路径尽量写成仓库相对路径，方便跨机器交接。"""
    try:
        return Path(path).resolve().relative_to(paths.PROJECT).as_posix()
    except (ValueError, OSError):
        return str(path)


def _grid_summary(cells: gpd.GeoDataFrame) -> dict:
    if cells.empty:
        return {"cells": 0, "eligible_cells": 0}
    eligible = cells.loc[cells["eligible"]]
    return {
        "cells": int(len(cells)),
        "eligible_cells": int(len(eligible)),
        "hotspot_cells": int(cells["is_hotspot"].sum()) if "is_hotspot" in cells else None,
        "score_min": round(float(cells["score"].min()), 2),
        "score_median": round(float(cells["score"].median()), 2),
        "score_p90": round(float(cells["score"].quantile(0.9)), 2),
        "score_max": round(float(cells["score"].max()), 2),
        "len_m": round(float(cells["len_m"].sum()), 1),
    }


def _build_summary(
    params: HotspotParams,
    grids: dict[int, gpd.GeoDataFrame],
    clusters: gpd.GeoDataFrame,
    clusters_by_size: dict[int, gpd.GeoDataFrame],
    top: list[dict],
    validation: dict,
    segment_count: int,
    warnings: list[str],
) -> dict:
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "params": params.to_dict(),
        "source": {
            "segments": _relative(paths.SEGMENTS),
            "segments_loaded": int(segment_count),
            "legacy_hotspots": _relative(paths.HOTSPOT_LEGACY),
        },
        "reference_grid_m": params.grid_size_m,
        "grids": {str(size): _grid_summary(cells) for size, cells in grids.items()},
        "clusters": int(len(clusters)),
        "clusters_by_grid": {
            str(size): int(len(frame)) for size, frame in clusters_by_size.items()
        },
        "top": top,
        "validation": validation,
        "warnings": warnings,
    }


def run_analysis(
    params: HotspotParams | None = None,
    *,
    segments: gpd.GeoDataFrame | None = None,
    output_dir: Path | None = None,
    write: bool = True,
    legacy_path: Path | None = None,
) -> HotspotResult:
    """执行一次完整热点分析。

    ``segments`` 可注入已读入的路段表，便于测试；``write=False`` 只返回
    内存结果，不触碰 ``data/output``。校验依赖缺失时只写 warning，不中断
    主流程。
    """
    params = params or HotspotParams()
    loaded = load_segments() if segments is None else segments
    warnings: list[str] = [
        "网格按 EPSG:32650 原点锚定；跨机复现必须保持同一网格尺寸和锚点。",
        "未按水体面删除临水路段；只按路段中点落格，避免误删东湖绿道等临水高分路段。",
    ]

    grids: dict[int, gpd.GeoDataFrame] = {}
    for size in params.all_grid_sizes_m:
        grids[size] = build_grid(loaded, params, grid_size_m=size)

    clusters_by_size: dict[int, gpd.GeoDataFrame] = {}
    output_sizes = tuple(dict.fromkeys((params.grid_size_m, *params.grid_sizes_m)))
    for size in output_sizes:
        grid = add_gi_star(grids[size], params)
        grid, size_clusters = label_clusters(grid, params)
        grids[size] = grid
        clusters_by_size[size] = size_clusters
    reference = grids[params.grid_size_m]
    clusters = clusters_by_size[params.grid_size_m]
    top = rank_top(reference, params.top_n)

    validation: dict = {
        "weighting": compare_weighting(reference, params.top_n),
        "scales": {},
    }
    for size, cells in grids.items():
        if size != params.grid_size_m:
            validation["scales"][str(size)] = compare_scales(reference, cells)

    legacy = load_legacy_hotspots(legacy_path)
    validation["legacy_50_points"] = (
        compare_legacy(reference, legacy)
        if legacy is not None
        else {"available": False, "reason": "旧热点结果缺失"}
    )
    if legacy is None:
        warnings.append(f"未找到旧热点结果：{legacy_path or paths.HOTSPOT_LEGACY}")

    if params.run_cluster_loops:
        validation["cluster_loops"] = validate_cluster_loops(clusters, params)
        if not validation["cluster_loops"].get("available"):
            warnings.append(
                "簇中心 5 km 环线验证未完成："
                + str(validation["cluster_loops"].get("reason", "未知原因"))
            )

    summary = _build_summary(
        params, grids, clusters, clusters_by_size, top, validation, len(loaded), warnings
    )
    result = HotspotResult(
        params=params,
        grids=grids,
        clusters=clusters,
        clusters_by_size=clusters_by_size,
        top=top,
        validation=validation,
        summary=summary,
        output_dir=Path(output_dir) if output_dir else None,
    )
    if write:
        write_outputs(result, output_dir)
    return result
