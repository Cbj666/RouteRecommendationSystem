# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：武汉慢跑适宜性与路线推荐系统（--onedir 绿色版）。"""

from pathlib import Path
from PyInstaller.utils.hooks import (
    collect_all,
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)

# SPECPATH 指向 packaging/ 目录，其父目录即项目根
ROOT = Path(SPECPATH).resolve().parent

datas = [
    (str(ROOT / "data" / "processed" / "running" / "v1" / "segments.gpkg"), "data/processed/running/v1"),
    (str(ROOT / "data" / "processed" / "running" / "v1" / "amap_sport_poi.csv"), "data/processed/running/v1"),
    (str(ROOT / "data" / "processed" / "running" / "v1" / "amap_toilet_poi.csv"), "data/processed/running/v1"),
    (str(ROOT / "data" / "processed" / "running" / "v1" / "score_summary.json"), "data/processed/running/v1"),
    (str(ROOT / "data" / "processed" / "running" / "graph" / "v1" / "run_graph.npz"), "data/processed/running/graph/v1"),
    (str(ROOT / "data" / "output" / "running" / "v1" / "web" / "water_green.geojson"), "data/output/running/v1/web"),
    (str(ROOT / "data" / "output" / "running" / "v1" / "hotspot" / "grid.json"), "data/output/running/v1/hotspot"),
    (str(ROOT / "frontend" / "app" / "dist"), "frontend_dist"),
]

binaries = []
hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
]

for pkg in ("pyogrio", "pyproj", "shapely", "webview"):
    pkg_datas, pkg_bins, pkg_hidden = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_bins
    hiddenimports += pkg_hidden

for pkg in ("uvicorn", "fastapi", "starlette", "pydantic"):
    hiddenimports += collect_submodules(pkg)

hiddenimports += collect_submodules("scipy.sparse.csgraph")
hiddenimports += collect_submodules("scipy.spatial")

# 避免意外打入测试/文档等无关重型模块
excludes = [
    "tkinter",
    "matplotlib",
    "pytest",
    "IPython",
    "jupyter",
]

a = Analysis(
    [str(ROOT / "backend" / "desktop_main.py")],
    pathex=[str(ROOT / "backend")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="WuhanRunning",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="WuhanRunning",
)
