# -*- coding: utf-8 -*-
"""热点分析的返回值模型。"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import geopandas as gpd

from .config import HotspotParams


@dataclass
class HotspotResult:
    """一次热点分析的内存结果；写出文件后 ``output_dir`` 指向产物目录。"""

    params: HotspotParams
    grids: dict[int, gpd.GeoDataFrame]
    clusters: gpd.GeoDataFrame
    top: list[dict]
    validation: dict
    summary: dict
    clusters_by_size: dict[int, gpd.GeoDataFrame] = field(default_factory=dict)
    output_dir: Path | None = None
