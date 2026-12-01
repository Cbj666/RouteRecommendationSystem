# -*- coding: utf-8 -*-
"""热点网格聚合的不变量。"""
from __future__ import annotations

import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString

from app.hotspot.config import HotspotParams
from app.hotspot.grid import build_grid
from app.hotspot.stats import rank_top


def _segments(rows):
    return gpd.GeoDataFrame(
        rows,
        geometry=[row["geometry"] for row in rows],
        crs="EPSG:32650",
    )


def test_weighted_mean_and_sample_threshold():
    rows = [
        {
            "length_m": 100.0,
            "score": 20.0,
            "in_boundary": 1,
            "s_safety": 20.0, "s_green": 20.0, "s_slope": 20.0,
            "s_cross": 20.0, "s_fac": 20.0, "s_air": 20.0,
            "geometry": LineString([(500100, 3000100), (500200, 3000100)]),
        },
        {
            "length_m": 300.0,
            "score": 80.0,
            "in_boundary": 1,
            "s_safety": 80.0, "s_green": 80.0, "s_slope": 80.0,
            "s_cross": 80.0, "s_fac": 80.0, "s_air": 80.0,
            "geometry": LineString([(500200, 3000200), (500400, 3000200)]),
        },
    ]
    cells = build_grid(
        _segments(rows),
        HotspotParams(grid_sizes_m=(500,), validation_grid_sizes_m=(), min_cell_length_m=0),
    )
    assert len(cells) == 1
    assert cells.iloc[0]["n_seg"] == 2
    assert cells.iloc[0]["len_m"] == 400
    assert cells.iloc[0]["score"] == 65
    assert cells.iloc[0]["eligible"]


def test_short_cell_is_not_ranked():
    rows = [{
        "length_m": 100.0,
        "score": 90.0,
        "in_boundary": 1,
        "s_safety": 90.0, "s_green": 90.0, "s_slope": 90.0,
        "s_cross": 90.0, "s_fac": 90.0, "s_air": 90.0,
        "geometry": LineString([(500100, 3000100), (500200, 3000100)]),
    }]
    cells = build_grid(
        _segments(rows),
        HotspotParams(grid_sizes_m=(500,), validation_grid_sizes_m=(), min_cell_length_m=500),
    )
    assert not cells.iloc[0]["eligible"]
    assert pd.isna(cells.iloc[0]["rank"])


def test_score_weights_can_override_score_column():
    rows = [{
        "length_m": 600.0,
        "score": 10.0,
        "in_boundary": 1,
        "s_safety": 100.0, "s_green": 0.0, "s_slope": 0.0,
        "s_cross": 0.0, "s_fac": 0.0, "s_air": 0.0,
        "geometry": LineString([(500100, 3000100), (500200, 3000100)]),
    }]
    cells = build_grid(
        _segments(rows),
        HotspotParams(
            grid_sizes_m=(500,),
            validation_grid_sizes_m=(),
            min_cell_length_m=0,
            score_weights={"safety": 1.0, "green": 0.0, "slope": 0.0,
                           "cross": 0.0, "fac": 0.0, "air": 0.0},
        ),
    )
    assert cells.iloc[0]["score"] == 100


def test_real_500m_grid_matches_project_contract(segments):
    """真实数据回归：任务书的 13,744 / 11,125 必须能复现。"""
    cells = build_grid(
        segments,
        HotspotParams(
            grid_sizes_m=(500,),
            validation_grid_sizes_m=(),
            min_cell_length_m=500,
        ),
    )
    assert len(cells) == 13_744
    assert int(cells["eligible"].sum()) == 11_125
    assert 56.0 < float(cells["score"].median()) < 57.0
    top = rank_top(cells, 5)
    assert top[0]["percentile"] == 100.0
    assert top[0]["place_name"]
