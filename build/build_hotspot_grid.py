# -*- coding: utf-8 -*-
"""构建热点地图网格、Gi* 热点簇与 Top20。

用法（任意工作目录）：
    .\\.venv\\Scripts\\python.exe build\\build_hotspot_grid.py
    .\\.venv\\Scripts\\python.exe build\\build_hotspot_grid.py --grid-size 500 --extra-grid-sizes 1000
    .\\.venv\\Scripts\\python.exe build\\build_hotspot_grid.py --validation-grid-sizes 300 500

默认读取冻结评分表，写：
    data/output/running/v1/hotspot/

真实网格、热点判定和统计参数集中在 ``backend/app/hotspot``，本脚本只做
参数解析和结果摘要打印，方便以后被 API 或批量实验复用。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import paths  # noqa: E402
from app.hotspot import HotspotParams, run_analysis  # noqa: E402


def _ints(values: list[str] | None) -> tuple[int, ...]:
    if not values:
        return ()
    return tuple(int(value) for value in values)


def _weights(value: str | None) -> dict[str, float] | None:
    if not value:
        return None
    result = {}
    for item in value.split(","):
        key, raw = item.split("=", 1)
        result[key.strip()] = float(raw)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="构建武汉跑步热点网格与热点簇")
    parser.add_argument("--grid-size", type=int, default=500, help="参考网格边长（米）")
    parser.add_argument(
        "--extra-grid-sizes", nargs="+", default=["1000"],
        help="额外输出的网格尺寸（米），默认 1000",
    )
    parser.add_argument(
        "--validation-grid-sizes", nargs="+", default=["300"],
        help="只用于尺度校验的网格尺寸，默认 300",
    )
    parser.add_argument("--min-length", type=float, default=500.0, help="参与排名的格最小路段长度")
    parser.add_argument("--z-threshold", type=float, default=1.96, help="Gi* 热点 z 阈值")
    parser.add_argument("--min-neighbors", type=int, default=3, help="边缘格最少邻居数")
    parser.add_argument("--min-cluster", type=int, default=5, help="热点簇最少格数")
    parser.add_argument("--fdr-alpha", type=float, default=None, help="可选 BH-FDR 阈值")
    parser.add_argument("--top", type=int, default=20, help="TopN")
    parser.add_argument("--high-score", type=float, default=65.0, help="高分路段阈值")
    parser.add_argument("--score-weights", default=None, help="按 s_* 重算综合分，如 safety=0.36,green=0.26,...")
    parser.add_argument("--output", type=Path, default=paths.HOTSPOT_OUTPUT, help="输出目录")
    parser.add_argument("--skip-validation", action="store_true", help="跳过尺度和旧结果校验")
    parser.add_argument("--skip-cluster-loops", action="store_true", help="跳过簇中心 5 km 环线验证")
    parser.add_argument("--no-write", action="store_true", help="只计算不写文件")
    args = parser.parse_args()

    params = HotspotParams(
        grid_size_m=args.grid_size,
        grid_sizes_m=(args.grid_size, *_ints(args.extra_grid_sizes)),
        validation_grid_sizes_m=() if args.skip_validation else _ints(args.validation_grid_sizes),
        min_cell_length_m=args.min_length,
        z_threshold=args.z_threshold,
        min_neighbor_count=args.min_neighbors,
        min_cluster_cells=args.min_cluster,
        fdr_alpha=args.fdr_alpha,
        top_n=args.top,
        high_score_threshold=args.high_score,
        score_weights=_weights(args.score_weights),
        run_cluster_loops=not args.skip_cluster_loops,
    )
    result = run_analysis(
        params,
        output_dir=args.output,
        write=not args.no_write,
    )
    summary = result.summary
    print(
        f"参考网格 {params.grid_size_m}m: "
        f"{summary['grids'][str(params.grid_size_m)]['cells']} 格 / "
        f"{summary['grids'][str(params.grid_size_m)]['eligible_cells']} 有效格"
    )
    print(
        f"热点格 {summary['grids'][str(params.grid_size_m)]['hotspot_cells']} / "
        f"热点簇 {summary['clusters']} / Top {len(result.top)}"
    )
    if result.output_dir:
        print(f"产物目录：{result.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
