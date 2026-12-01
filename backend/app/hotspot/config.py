# -*- coding: utf-8 -*-
"""热点地图分析参数与领域常量。

所属模块：热点分析配置层。

本模块只放“可调口径”，不读取数据、不写文件。网格计算、统计检验和文件
导出分别由 ``grid``、``stats``、``io`` 负责，避免分析参数散落在脚本里。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Mapping

SUB_DIMENSIONS = ("safety", "green", "slope", "cross", "fac", "air")
SUB_COLUMNS = tuple(f"s_{name}" for name in SUB_DIMENSIONS)

DEFAULT_SCORE_WEIGHTS = {
    "safety": 0.36,
    "green": 0.26,
    "slope": 0.06,
    "cross": 0.15,
    "fac": 0.06,
    "air": 0.11,
}

SCORE_BINS = (35.0, 50.0, 65.0, 80.0)
GRADE_LABELS = ("差", "一般", "较好", "好", "很好")

# 仅用于给热点簇生成可读名称；不参与评分或排名。
LANDMARKS = (
    ("东湖磨山", 114.415, 30.555),
    ("东湖绿道", 114.435, 30.575),
    ("武汉大学", 114.355, 30.535),
    ("沙湖", 114.335, 30.575),
    ("光谷广场", 114.400, 30.505),
    ("南湖", 114.340, 30.490),
    ("汉口江滩", 114.295, 30.590),
    ("青山江滩", 114.385, 30.620),
    ("汤逊湖", 114.380, 30.450),
    ("后官湖", 114.250, 30.500),
)

# 区级兜底地名；只用于把“最近地名”从几个景区扩展到全市可读位置。
DISTRICT_CENTERS = (
    ("江岸", 114.309, 30.600),
    ("江汉", 114.270, 30.601),
    ("硚口", 114.214, 30.569),
    ("汉阳", 114.218, 30.554),
    ("武昌", 114.316, 30.554),
    ("青山", 114.386, 30.640),
    ("洪山", 114.343, 30.500),
    ("东西湖", 114.137, 30.620),
    ("汉南", 114.084, 30.309),
    ("蔡甸", 114.029, 30.582),
    ("江夏", 114.321, 30.376),
    ("黄陂", 114.375, 30.882),
    ("新洲", 114.801, 30.841),
)


@dataclass(frozen=True)
class HotspotParams:
    """一次热点分析的全部可调参数。

    参数保持不可变，方便把同一份参数写入 ``summary.json``、复现实验和
    以后通过 API 覆盖默认值。``score_weights`` 为 ``None`` 时使用评分表中
    已经算好的 ``score``；传入权重时按 ``s_*`` 子分重新加权，便于换口径。
    """

    grid_size_m: int = 500
    grid_sizes_m: tuple[int, ...] = (500, 1000)
    validation_grid_sizes_m: tuple[int, ...] = (300,)
    min_cell_length_m: float = 500.0
    z_threshold: float = 1.96
    min_neighbor_count: int = 3
    min_cluster_cells: int = 5
    fdr_alpha: float | None = None
    run_cluster_loops: bool = True
    cluster_loop_max: int = 0
    cluster_loop_target_m: float = 5000.0
    top_n: int = 20
    high_score_threshold: float = 65.0
    score_weights: Mapping[str, float] | None = None
    landmark_max_km: float = 5.0
    road_fallback_max_m: float = 3000.0
    metric_crs: str = "EPSG:32650"
    output_crs: str = "EPSG:4326"

    def __post_init__(self) -> None:
        if self.grid_size_m <= 0:
            raise ValueError("grid_size_m 必须大于 0")
        if any(size <= 0 for size in self.grid_sizes_m + self.validation_grid_sizes_m):
            raise ValueError("网格尺寸必须大于 0")
        if self.min_cell_length_m < 0:
            raise ValueError("min_cell_length_m 不能为负")
        if self.z_threshold <= 0:
            raise ValueError("z_threshold 必须大于 0")
        if self.min_neighbor_count < 0:
            raise ValueError("min_neighbor_count 不能为负")
        if self.min_cluster_cells < 1:
            raise ValueError("min_cluster_cells 必须至少为 1")
        if self.top_n < 1:
            raise ValueError("top_n 必须至少为 1")
        if self.score_weights is not None:
            missing = set(SUB_DIMENSIONS) - set(self.score_weights)
            if missing:
                raise ValueError(f"score_weights 缺少维度：{sorted(missing)}")
            if sum(float(v) for v in self.score_weights.values()) <= 0:
                raise ValueError("score_weights 的权重和必须大于 0")

    @property
    def all_grid_sizes_m(self) -> tuple[int, ...]:
        """参考网格 + 验证网格，去重且保持参考网格在前。"""
        values = (self.grid_size_m, *self.grid_sizes_m, *self.validation_grid_sizes_m)
        return tuple(dict.fromkeys(int(v) for v in values))

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["grid_sizes_m"] = list(self.grid_sizes_m)
        payload["validation_grid_sizes_m"] = list(self.validation_grid_sizes_m)
        payload["score_weights"] = (
            dict(self.score_weights) if self.score_weights is not None else None
        )
        return payload


def grade_of(score: float) -> str:
    """按项目定版分档线返回等级。"""
    for boundary, label in zip(SCORE_BINS, GRADE_LABELS):
        if score <= boundary:
            return label
    return GRADE_LABELS[-1]


def nearest_place(lng: float, lat: float, max_landmark_km: float = 5.0) -> str:
    """返回最近地名：优先内置地标，超出半径后退回最近区名。"""
    best_name = "武汉"
    best_km = float("inf")
    for name, place_lng, place_lat in LANDMARKS:
        dx = (lng - place_lng) * 95.5
        dy = (lat - place_lat) * 111.0
        km = math.hypot(dx, dy)
        if km < best_km:
            best_km = km
            best_name = name
    if best_km <= max_landmark_km:
        return best_name

    district_name = "武汉"
    district_km = float("inf")
    for name, place_lng, place_lat in DISTRICT_CENTERS:
        dx = (lng - place_lng) * 95.5
        dy = (lat - place_lat) * 111.0
        km = math.hypot(dx, dy)
        if km < district_km:
            district_km = km
            district_name = name
    return district_name
