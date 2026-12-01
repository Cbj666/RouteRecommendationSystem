# -*- coding: utf-8 -*-
"""热点簇中心的 5 km 环线交叉验证。

这是任务书要求的“簇中心吸附后跑一次 5 km 环线”验证，不参与网格排名。
单独放在本模块，避免网格/统计层反向依赖路线算法。
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
from scipy.stats import spearmanr

from .config import HotspotParams


def validate_cluster_loops(
    clusters: gpd.GeoDataFrame,
    params: HotspotParams,
) -> dict:
    if clusters is None or clusters.empty:
        return {"available": False, "reason": "没有热点簇"}

    try:
        from app import running

        graph = running.load_or_build()
    except Exception as error:  # noqa: BLE001 - 验证失败不应抹掉主分析结果
        return {"available": False, "reason": f"路线图不可用：{error}"}

    frame = clusters
    if params.cluster_loop_max and params.cluster_loop_max > 0:
        frame = frame.head(params.cluster_loop_max)

    rows = []
    for _, cluster in frame.iterrows():
        lng = float(cluster["center_lng"])
        lat = float(cluster["center_lat"])
        loops = running.generate_loops(
            graph,
            lng,
            lat,
            target_m=params.cluster_loop_target_m,
            max_candidates=6,
        )
        scores = sorted(
            (float(item["score"]) for item in loops if "score" in item),
            reverse=True,
        )
        top3 = float(np.mean(scores[:3])) if scores else None
        rows.append(
            {
                "cluster_id": str(cluster["cluster_id"]),
                "cluster_name": str(cluster["cluster_name"]),
                "place_name": str(cluster.get("place_name", "")),
                "road_name": str(cluster.get("road_name", "")),
                "mean_score": round(float(cluster["mean_score"]), 2),
                "center_lng": round(lng, 6),
                "center_lat": round(lat, 6),
                "loop_count": int(len(scores)),
                "loop_top3": None if top3 is None else round(top3, 2),
                "loop_best": None if not scores else round(scores[0], 2),
            }
        )

    pairs = [
        (row["mean_score"], row["loop_top3"])
        for row in rows
        if row["loop_top3"] is not None
    ]
    rho = None
    if len(pairs) >= 2:
        value = spearmanr([p[0] for p in pairs], [p[1] for p in pairs]).statistic
        if np.isfinite(value):
            rho = round(float(value), 4)

    return {
        "available": True,
        "target_m": params.cluster_loop_target_m,
        "clusters_checked": len(rows),
        "clusters_with_loops": len(pairs),
        "spearman_grid_vs_loop": rho,
        "clusters": rows,
    }
