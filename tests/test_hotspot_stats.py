# -*- coding: utf-8 -*-
"""Gi*、热点簇和跨尺度校验的合成数据测试。"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
from shapely.geometry import box

from app.hotspot.config import HotspotParams
from app.hotspot.stats import add_gi_star, label_clusters, compare_weighting


def _cells(size=5):
    rows = []
    for iy in range(size):
        for ix in range(size):
            distance = abs(ix - size // 2) + abs(iy - size // 2)
            score = 90.0 if distance <= 1 else (55.0 if distance <= 3 else 35.0)
            rows.append({
                "ix": ix, "iy": iy, "cell_id": f"H_{ix}_{iy}",
                "score": score, "score_simple": score + ix * 0.1,
                "len_m": 1000.0, "eligible": True, "center_lng": 114.3 + ix * 0.01,
                "center_lat": 30.5 + iy * 0.01,
                "geometry": box(ix * 500, iy * 500, (ix + 1) * 500, (iy + 1) * 500),
            })
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:32650").to_crs(4326)


def test_gi_star_flags_local_high_cluster():
    cells = add_gi_star(_cells(), HotspotParams(min_cluster_cells=1))
    center = cells.loc[(cells["ix"] == 2) & (cells["iy"] == 2)]
    assert bool(center.iloc[0]["is_hotspot"])
    assert float(center.iloc[0]["z_score"]) > 1.96


def test_cluster_labels_are_assigned():
    cells = add_gi_star(_cells(), HotspotParams(min_cluster_cells=1))
    labeled, clusters = label_clusters(cells, HotspotParams(min_cluster_cells=1))
    assert len(clusters) >= 1
    assert labeled["cluster_id"].notna().any()


def test_weighting_validation_reports_rank_correlation():
    result = compare_weighting(_cells())
    assert result["available"]
    assert result["spearman"] is not None
