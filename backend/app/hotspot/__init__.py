# -*- coding: utf-8 -*-
"""热点地图分析包。

对外只暴露参数和服务入口；计算、统计、I/O 的职责分别位于子模块。
"""
from .config import HotspotParams
from .models import HotspotResult
from .service import run_analysis

__all__ = ["HotspotParams", "HotspotResult", "run_analysis"]
