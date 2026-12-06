# -*- coding: utf-8 -*-
"""Generate the revised 10-minute presentation deck (13 slides).

Reads embedded screenshots directly from G7结课汇报-20261130.pptx plus local
assets, applies all agreed fixes (formulas, numbering, facility scope, typography,
slide merging, and weight comparison chart), and writes:
    presentation/G7结课汇报-20261206-10min.pptx
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
PRES_DIR = ROOT / "presentation"
SRC_PPTX = PRES_DIR / "G7结课汇报-20261130.pptx"
OUT_PPTX = PRES_DIR / "G7结课汇报-20261206-10min.pptx"

W, H = 13.333, 7.5
# 简约扁平 · 低饱和绿色系
BG = "FAFBF9"      # 近白（带极淡绿灰）
INK = "34493F"     # 深灰绿：标题 / 深色底
GREEN = "4F6F5E"   # 鼠尾草深绿：强调文字
MID = "8BA597"     # 灰绿：次级色块
PALE = "E3EBE5"    # 浅雾绿：主卡片
MINT = "C3D3C8"    # 薄荷灰：深底上的浅字
ORANGE = "5F8068"  # 原橙色强调 → 深苔藓绿（保持变量名，全局去橙）
TEXT = "2E3B35"    # 正文
MUTED = "6E7F75"   # 注释
SOFT = "EEF2EF"    # 次卡片
LINE = "D9E2DC"    # 分隔线
FONT = "Microsoft YaHei"


def rgb(hex_str: str) -> RGBColor:
    return RGBColor.from_string(hex_str)


def load_embedded_media(pptx_path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(pptx_path) as z:
        return {
            name.split("/")[-1]: z.read(name)
            for name in z.namelist()
            if name.startswith("ppt/media/") and name.endswith(".png")
        }


MEDIA = load_embedded_media(SRC_PPTX)

prs = Presentation()
prs.slide_width = Inches(W)
prs.slide_height = Inches(H)
prs.core_properties.title = "城市慢跑 / 慢骑环境的量化评价与路线推荐系统"
prs.core_properties.subject = "以武汉为例 · 结课汇报（10分钟精简版）"
prs.core_properties.author = "G7"
BLANK = prs.slide_layouts[6]


def rect(slide, x: float, y: float, w: float, h: float, fill: str, line_c: str | None = None, line_pt: float = 1.0):
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = rgb(fill)
    if line_c:
        sh.line.color.rgb = rgb(line_c)
        sh.line.width = Pt(line_pt)
    else:
        sh.line.fill.background()
    sh.shadow.inherit = False
    return sh


def round_rect(slide, x: float, y: float, w: float, h: float, fill: str, line_c: str | None = None, line_pt: float = 1.0):
    """扁平风格：纯色块、无圆角、无描边、无阴影（line_c 参数被忽略）。"""
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = rgb(fill)
    sh.line.fill.background()
    sh.shadow.inherit = False
    return sh


def hline(slide, x: float, y: float, w: float, color: str = LINE, pt: float = 1.0):
    sh = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x), Inches(y), Inches(x + w), Inches(y))
    sh.line.color.rgb = rgb(color)
    sh.line.width = Pt(pt)
    return sh


def chevron(slide, x: float, y: float, w: float = 0.24, color: str = MID):
    """扁平步骤连接符：纯文字 ›，代替细箭头。"""
    return txt(slide, "›", x, y, w, 0.5, size=24, color=color, bold=True, align=PP_ALIGN.CENTER)


def arrow(slide, x1: float, y1: float, x2: float, y2: float, color: str = MID, pt: float = 1.5):
    sh = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    sh.line.color.rgb = rgb(color)
    sh.line.width = Pt(pt)
    sh.line.end_arrowhead = True
    return sh


def txt(
    slide,
    text: str,
    x: float,
    y: float,
    w: float,
    h: float,
    size: float = 14,
    color: str = TEXT,
    bold: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.18,
):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = valign
    for idx, line_str in enumerate(str(text).split("\n")):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_before = Pt(0)
        p.space_after = Pt(2)
        p.line_spacing = line_spacing
        r = p.add_run()
        r.text = line_str
        r.font.name = FONT
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = rgb(color)
    return box


def add_img_bytes(slide, data: bytes, x: float, y: float, w: float, h: float, border: str | None = None):
    with Image.open(io.BytesIO(data)) as im:
        iw, ih = im.size
    sc = min(w / iw, h / ih)
    ww, hh = iw * sc, ih * sc
    xx = x + (w - ww) / 2
    yy = y + (h - hh) / 2
    if border:
        # 扁平衬底：浅绿色块代替描边
        rect(slide, xx - 0.08, yy - 0.08, ww + 0.16, hh + 0.16, SOFT)
    return slide.shapes.add_picture(io.BytesIO(data), Inches(xx), Inches(yy), width=Inches(ww), height=Inches(hh))


def add_img_file(slide, path: Path, x: float, y: float, w: float, h: float, border: str | None = None):
    return add_img_bytes(slide, path.read_bytes(), x, y, w, h, border=border)


def base_slide(kicker: str, title: str, page_num: int, total: int = 13, subtitle: str | None = None):
    s = prs.slides.add_slide(BLANK)
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(BG)
    rect(s, 0.58, 0.36, 0.08, 0.24, ORANGE)
    txt(s, kicker, 0.74, 0.34, 8.0, 0.28, size=12, color=GREEN, bold=True)
    txt(s, title, 0.58, 0.66, 12.1, 0.54, size=26, color=INK, bold=True)
    if subtitle:
        txt(s, subtitle, 0.60, 1.24, 12.0, 0.34, size=14, color=MUTED)
        hline(s, 0.58, 1.64, 12.17, LINE, 0.8)
    else:
        hline(s, 0.58, 1.32, 12.17, LINE, 0.8)

    hline(s, 0.58, 7.02, 12.17, LINE, 0.6)
    txt(s, "城市慢跑 / 慢骑环境适宜性评价与路线推荐 · 武汉", 0.58, 7.08, 9.0, 0.28, size=11, color=MUTED)
    txt(s, f"{page_num:02d} / {total:02d}", 11.4, 7.08, 1.35, 0.28, size=11, color=GREEN, bold=True, align=PP_ALIGN.RIGHT)
    return s


def set_notes(slide, text: str):
    slide.notes_slide.notes_text_frame.text = text


# ==============================================================================
# P01 封面（20s）
# ==============================================================================
s = prs.slides.add_slide(BLANK)
s.background.fill.solid()
s.background.fill.fore_color.rgb = rgb(INK)
rect(s, 0, 0, 0.20, H, ORANGE)
add_img_bytes(s, MEDIA["image1.png"], 6.85, 0.55, 6.0, 6.4)
txt(s, "城市空间分析 · 课程项目汇报", 0.78, 0.88, 5.8, 0.34, size=13, color=MINT, bold=True)
txt(s, "城市慢跑 / 慢骑环境的\n量化评价与路线推荐系统", 0.78, 1.55, 6.0, 1.75, size=32, color=BG, bold=True, line_spacing=1.25)
rect(s, 0.78, 3.45, 0.85, 0.08, ORANGE)
txt(s, "——以武汉为例", 0.78, 3.72, 5.4, 0.48, size=20, color=MINT, bold=True)
round_rect(s, 0.78, 4.55, 5.75, 0.88, GREEN)
txt(s, "9.1 万段路网  ·  六维评价  ·  环线 / 单行线  ·  双页签交互", 0.96, 4.78, 5.4, 0.44, size=13.5, color=BG, bold=True)
txt(s, "结课汇报 · G7 组   |   2026 年 12 月", 0.78, 6.65, 5.8, 0.35, size=12, color=MINT)
set_notes(s, "20 秒。各位老师好，我们是 G7 组，汇报题目是《城市慢跑/慢骑环境的量化评价与路线推荐系统——以武汉为例》。核心目标：把“去哪儿跑”从经验问题做成可计算、可解释、可演示的系统。汇报约 9 分钟，随后进入 15 分钟系统功能演示与问答。")


# ==============================================================================
# P02 01 · 项目背景（45s）
# ==============================================================================
s = base_slide("01 · 项目背景", "同样 5 公里，环境体验并不相同", 2, subtitle="把“该走哪里”从经验问题，变成可计算、可解释的问题")
cards_p2 = [
    ("01", "路线选择缺少量化依据", "同样 5 公里，滨江绿道与主干道旁在噪声、尾气、过街与安全性上截然不同，但普通地图上看不出来。"),
    ("02", "绿道与滨水供给已较充足", "绿道、公园步道与环湖路近年大量建成；痛点不是没有路，而是找不到好路。"),
    ("03", "现有工具缺少环境评价与定制", "主流运动 App 主要是轨迹热力图加手动收藏，不解释为什么好、不支持避主干道或平坦偏好。"),
]
for idx, (num, head, body) in enumerate(cards_p2):
    y = 1.92 + idx * 1.62
    round_rect(s, 0.58, y, 6.35, 1.42, SOFT, LINE, 0.8)
    round_rect(s, 0.78, y + 0.24, 0.52, 0.52, GREEN if idx < 2 else ORANGE)
    txt(s, num, 0.78, y + 0.30, 0.52, 0.40, size=14, color=BG, bold=True, align=PP_ALIGN.CENTER)
    txt(s, head, 1.48, y + 0.18, 5.25, 0.36, size=16, color=INK, bold=True)
    txt(s, body, 1.48, y + 0.60, 5.25, 0.72, size=13, color=MUTED)

add_img_bytes(s, MEDIA["image2.png"], 7.20, 1.88, 5.55, 4.92, border=LINE)
set_notes(s, "45 秒。三个出发点：同样 5 公里体验天差地别；武汉绿道与滨江场地已较丰富；但主流运动 App 只给热力轨迹与收藏，不解释环境质量也不可按偏好定制。因此我们要让路段适宜性可计算。")


# ==============================================================================
# P03 02 · 系统定位（40s）
# ==============================================================================
s = base_slide("02 · 系统定位", "把环境的量化评价拆成三个可计算的问题", 3, subtitle="同一套路网与评价口径，同时支撑路段打分、环线规划与单行线推荐")
qs = [
    ("Q1", "量化：每段路 0–100 分", "六维指标 + 显式权重；每一维都能回溯到一条公式和一个公开数据源。"),
    ("Q2", "组织：高分路段拼成闭环", "半程折返选折点；回程对去程边双向加价，避免原路折返；单行线不回头。"),
    ("Q3", "解释：分数可拆解、可复核", "逐维子分可查、三项偏好实时重算、权重扰动可复算检验。"),
]
for idx, (tag, head, body) in enumerate(qs):
    y = 1.95 + idx * 1.60
    round_rect(s, 0.58, y, 5.55, 1.38, PALE if idx == 0 else SOFT, LINE, 0.8)
    rect(s, 0.58, y, 0.10, 1.38, ORANGE if idx == 1 else GREEN)
    txt(s, f"{tag}  {head}", 0.84, y + 0.18, 5.1, 0.38, size=16, color=INK, bold=True)
    txt(s, body, 0.84, y + 0.62, 5.1, 0.66, size=13.5, color=TEXT)

add_img_file(s, PRES_DIR / "assets" / "p3-routes.png", 6.38, 1.92, 6.35, 4.35, border=LINE)
txt(s, "同一起点演示：5 km 环线（闭合）与 10 km 单行线（不回头）", 6.38, 6.38, 6.35, 0.38, size=12.5, color=MUTED, align=PP_ALIGN.CENTER)
set_notes(s, "40 秒。系统拆成三个问题：Q1 量化每段路 0-100 分；Q2 组织成可跑完的闭环或单行线；Q3 每个分数都可拆解、可调偏好、可复核。右侧是同一起点生成的 5 km 环线和 10 km 单行线对比。")


# ==============================================================================
# P04 03 · 数据与来源（45s）
# ==============================================================================
s = base_slide("03 · 数据与来源", "五类公开数据，拼成可计算的空间底图", 4, subtitle="零人工标注；统一 WGS84 存储，长度与坡度在 EPSG:32650 投影下计算")

rows_p4 = [
    ("数据源", "尺度 · 规模", "在本系统中的作用"),
    ("OSM 路网（PBF / Shapefile）", "91,203 段 · 4.7 万 km", "图结构拓扑、道路等级、单行与交叉口度"),
    ("SRTM 数字高程模型", "30 m 网格 · 9 幅瓦片", "高斯平滑后求路段平均坡度与累计爬升"),
    ("ESA WorldCover 土地覆盖", "10 m 栅格 · 6 幅瓦片", "树冠覆盖率、绿地覆盖与绿地邻近距离"),
    ("多源设施 POI（高德 + OSM）", "14,542 处（含公厕 5,117）", "高德场馆 4,081 + OSM 配套 5,344 + 高德公厕 5,117；另有 5,839 公厕图层"),
    ("CHAP 近地表空气再分析", "1 km · 2024 年均", "年均 PM2.5 / NO₂，用于宏观空气区域校正"),
]
tbl_shape = s.shapes.add_table(len(rows_p4), 3, Inches(0.58), Inches(1.86), Inches(12.17), Inches(3.22))
tbl = tbl_shape.table
tbl.columns[0].width = Inches(3.55)
tbl.columns[1].width = Inches(3.15)
tbl.columns[2].width = Inches(5.47)
for r_i, row in enumerate(rows_p4):
    for c_i, val in enumerate(row):
        cell = tbl.cell(r_i, c_i)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.fill.solid()
        cell.fill.fore_color.rgb = rgb(INK if r_i == 0 else (SOFT if r_i % 2 == 1 else BG))
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        run = p.add_run()
        run.text = val
        run.font.name = FONT
        run.font.size = Pt(13 if r_i == 0 else 12.5)
        run.font.bold = (r_i == 0 or c_i == 0)
        run.font.color.rgb = rgb(BG if r_i == 0 else TEXT)

kpis_p4 = [
    ("12 GB", "原始数据（本地，不入库）"),
    ("45 MB", "派生评分表，可一键重建"),
    ("91,203", "参与六维评分的路段数"),
    ("0", "人工标注 / 众包打分"),
]
for i, (num, desc) in enumerate(kpis_p4):
    x = 0.58 + i * 3.10
    round_rect(s, x, 5.32, 2.88, 1.05, PALE if i < 2 else SOFT, LINE, 0.8)
    txt(s, num, x + 0.18, 5.40, 2.52, 0.48, size=24, color=ORANGE if i == 0 else GREEN, bold=True)
    txt(s, desc, x + 0.18, 5.92, 2.52, 0.34, size=12, color=MUTED, bold=True)

txt(s, "数据契约：坐标统一 WGS84（EPSG:4326）；距离、坡度与缓冲区一律先投影到 UTM Zone 50N（EPSG:32650）计算，避免经纬度平面变形。", 0.58, 6.52, 12.17, 0.36, size=12, color=MUTED)
set_notes(s, "45 秒。五类公开数据、零人工标注。特别说明设施口径已补充高德公厕 5,117 个，连同高德场馆与 OSM 配套共 14,542 处设施点，前端另提供 5,839 个公厕独立图层。12 GB 原始数据不入库，仅保留 45 MB 派生表和可复现脚本。")


# ==============================================================================
# P05 04 · 数据处理（40s）
# ==============================================================================
s = base_slide("04 · 数据处理", "六步离线管线：从 12 GB 原始数据到一张评分表", 5, subtitle="全部脚本可一键复跑，任何人重跑都能得到同一张 9.1 万行评分表")

pipe_steps = [
    ("1", "采集", "OSM / SRTM\nWorldCover / POI\nCHAP 再分析", "12 GB 原始"),
    ("2", "统一", "去重、字段对齐\n统一投影\nEPSG:32650", "91,203 段路网"),
    ("3", "取指标", "坡度 σ=150 m\n树冠 120 m 窗口\n距离 / 路口统计", "每段一条特征"),
    ("4", "归一化", "单调变换\n方向统一\n越高越好", "6 个 0–100 子分"),
    ("5", "加权", "权重合计 1.00\n35/50/65/80\n划分五档", "score + grade"),
    ("6", "落表", "写回 GeoPackage\n管线一键复跑\n不依赖手工操作", "27 字段 / 45 MB"),
]
for i, (num, head, body, out_tag) in enumerate(pipe_steps):
    x = 0.58 + i * 2.06
    round_rect(s, x, 1.98, 1.88, 3.10, SOFT, LINE, 0.9)
    round_rect(s, x + 0.16, 2.14, 0.42, 0.42, GREEN if i < 5 else ORANGE)
    txt(s, num, x + 0.16, 2.18, 0.42, 0.34, size=14, color=BG, bold=True, align=PP_ALIGN.CENTER)
    txt(s, head, x + 0.68, 2.18, 1.08, 0.36, size=16, color=INK, bold=True)
    txt(s, body, x + 0.16, 2.74, 1.56, 1.45, size=12.5, color=TEXT, line_spacing=1.28)
    round_rect(s, x + 0.14, 4.42, 1.60, 0.46, PALE)
    txt(s, out_tag, x + 0.16, 4.49, 1.56, 0.34, size=11.5, color=GREEN, bold=True, align=PP_ALIGN.CENTER)
    if i < 5:
        chevron(s, x + 1.85, 3.20, 0.24)

round_rect(s, 0.58, 5.38, 12.17, 1.32, PALE, LINE, 0.8)
rect(s, 0.58, 5.38, 0.10, 1.32, ORANGE)
txt(s, "离线处理解决的两个关键 GIS 坑", 0.84, 5.48, 11.6, 0.34, size=14.5, color=INK, bold=True)
txt(s, "• SRTM 假坡度：30 m 高程逐点差分会把锯齿算成假陡坡（城区中位 2.66%），先做 σ = 150 m 高斯平滑再求梯度。\n• WorldCover 镶嵌错位：按全城 bbox 读单瓦片时瓦片外补 0 会覆盖相邻瓦片，改为按 >0 像元掩膜 1:1 合成。", 0.84, 5.88, 11.6, 0.72, size=12.5, color=TEXT, line_spacing=1.25)
set_notes(s, "40 秒。六步流水线：采集、统一投影、提取指标、归一化、加权和落表。同时我们解决了两个典型 GIS 数据坑：SRTM 必须先做 σ=150m 平滑消噪；WorldCover 镶嵌必须按 >0 像元掩膜合成。")


# ==============================================================================
# P06 05 · 系统架构（45s）
# ==============================================================================
s = base_slide("05 · 系统架构", "数据、计算、服务、交互四层，前端不读 data/", 6, subtitle="单向向下依赖：改权重或更新路网只需重跑离线管线，前端零改动")
add_img_file(s, PRES_DIR / "assets" / "arch-layers.png", 0.58, 1.82, 12.17, 4.45, border=LINE)
round_rect(s, 0.58, 6.38, 12.17, 0.50, SOFT, LINE, 0.6)
txt(s, "工程亮点：FastAPI 13 路由 · 0.01° 预切视口索引 + LRU + ETag（12–27 ms） · 前端 SVG 160% 合成器平移（主线程 52 ms）", 0.76, 6.48, 11.8, 0.32, size=12.5, color=INK, bold=True, align=PP_ALIGN.CENTER)
set_notes(s, "45 秒。四层单向依赖：数据层、计算层、FastAPI 13 路由服务层、Vue 双页签交互层。前端只通过 HTTP 消费最小化 JSON，视口路网走 0.01° 预切索引加缓存只需 12-27 ms。")


# ==============================================================================
# P07 06 · 评价算法（60s）
# ==============================================================================
s = base_slide("06 · 评价算法", "六维适宜性评价与显式函数族", 7, subtitle="权重合计 1.00（v2 定版），score 为六维加权平均；分档线 35 / 50 / 65 / 80")

dims = [
    ("安全", "0.36", "阶梯查表 + 距离扣分", "按道路等级：footway 95、residential 70、主干道 18–10；距主干道 <50 m 扣 15 分，<20 m 再扣 10 分。", GREEN),
    ("绿化", "0.26", "树冠饱和 + 绿地距离", "s_green = 0.7×树冠饱和分 + 0.3×绿地距离分；树冠项取 0.8×树冠 + 0.2×绿地后指数饱和，距离项 1500 m 截断", GREEN),
    ("过街", "0.15", "线性扣分（主动反号）", "200 m 内交叉口（度 ≥3）每处扣 7 分，14 处归零。跑步要连续，与步行指数方向相反。", ORANGE),
    ("空气", "0.11", "线性映射（区域校正）", "NO₂ 10 µg/m³（WHO）→ 100 分，40 µg/m³（国标二级）→ 0 分；1 km 网格仅做区域校正。", MID),
    ("坡度", "0.06", "线性衰减", "平均坡度每 1% 扣 10 分，≥10% 记 0 分。武汉城区平缓（中位 88 分），主要压制极端陡坡。", MID),
    ("设施", "0.06", "指数衰减", "到最近设施点（共 14,542 处）的距离按 500 m 衰减：0 m→100，500 m→37，1 km→14。", MID),
]
for idx, (name, w_str, ftype, desc, accent) in enumerate(dims):
    col = idx % 3
    row = idx // 3
    x = 0.58 + col * 4.12
    y = 1.82 + row * 2.34
    round_rect(s, x, y, 3.92, 2.16, SOFT, LINE, 0.8)
    rect(s, x, y, 3.92, 0.08, accent)
    txt(s, name, x + 0.18, y + 0.20, 1.4, 0.40, size=18, color=INK, bold=True)
    round_rect(s, x + 2.68, y + 0.20, 1.06, 0.38, PALE)
    txt(s, f"权重 {w_str}", x + 2.68, y + 0.24, 1.06, 0.30, size=12.5, color=GREEN, bold=True, align=PP_ALIGN.CENTER)
    txt(s, ftype, x + 0.18, y + 0.66, 3.56, 0.30, size=12.5, color=ORANGE if accent == ORANGE else GREEN, bold=True)
    txt(s, desc, x + 0.18, y + 1.02, 3.56, 1.04, size=12.5, color=TEXT, line_spacing=1.22)

txt(s, "文献依据与已知局限：指标分层参照刘信知等（2025）；树冠采用 ESA 卫星覆盖率而非街景绿视率，两者相关系数 r = 0.617（高时雨等，2026）。", 0.58, 6.54, 12.17, 0.36, size=11.5, color=MUTED)
set_notes(s, "50 秒。逐维说明公式与数据源。特别强调两处：绿化是 0.7 树冠指数饱和分加上 0.3 的 1500m 绿地距离分；过街主动反号是因为跑步追求连续性。同时交底卫星树冠与街景绿视率 r=0.617。")


# ==============================================================================
# P08 07 · 调参与检验（55s）
# ==============================================================================
s = base_slide("07 · 调参与检验", "权重演进与 16 组敏感性检验", 8, subtitle="从“体感初值 0.95”到“公开阈值 + 区分度修正 1.00”，全网排序高度稳健")

wt_rows = [
    ("维度", "初始 v1", "定版 v2", "调整理由"),
    ("安全", "0.30", "0.36", "std 26.7，最贴体感、区分度高"),
    ("绿化", "0.25", "0.26", "核心环境感知维度"),
    ("过街", "0.10", "0.15", "std 39.9，决定跑动连续性"),
    ("空气", "—", "0.11", "补齐 1 km NO₂ 区域校正"),
    ("坡度", "0.20", "0.06", "武汉中位 88 分，降权压陡坡"),
    ("设施", "0.10", "0.06", "只算最近点且与空气负相关 −0.70"),
    ("合计", "0.95", "1.00", "score 即六维加权平均（满分 100）"),
]
t2 = s.shapes.add_table(len(wt_rows), 4, Inches(0.58), Inches(1.86), Inches(6.25), Inches(3.38)).table
t2.columns[0].width = Inches(0.88)
t2.columns[1].width = Inches(0.95)
t2.columns[2].width = Inches(0.95)
t2.columns[3].width = Inches(3.47)
for r_i, row in enumerate(wt_rows):
    for c_i, val in enumerate(row):
        cell = t2.cell(r_i, c_i)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.fill.solid()
        if r_i == 0:
            cell.fill.fore_color.rgb = rgb(INK)
        elif r_i == len(wt_rows) - 1:
            cell.fill.fore_color.rgb = rgb(PALE)
        else:
            cell.fill.fore_color.rgb = rgb(SOFT if r_i % 2 == 1 else BG)
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER if c_i in (1, 2) else PP_ALIGN.LEFT
        run = p.add_run()
        run.text = val
        run.font.name = FONT
        run.font.size = Pt(12 if r_i > 0 else 12.5)
        run.font.bold = (r_i == 0 or r_i == len(wt_rows) - 1 or c_i == 2)
        run.font.color.rgb = rgb(BG if r_i == 0 else (GREEN if c_i == 2 else TEXT))

kpis_p8 = [
    ("9.9 → 12.4", "全网分数标准差 +25%\n拉开了路段区分度"),
    ("ρ ≥ 0.9941", "16 组单维 ±20% 扰动\nSpearman 秩相关极稳"),
    ("0.98 / 0.87", "v2 与 v1 秩相关 0.98\n前 10% 高分重合 0.87"),
]
for i, (val, lbl) in enumerate(kpis_p8):
    x = 0.58 + i * 2.12
    round_rect(s, x, 5.42, 2.00, 1.05, SOFT, LINE, 0.8)
    txt(s, val, x + 0.10, 5.48, 1.80, 0.38, size=17, color=ORANGE if i == 1 else GREEN, bold=True, align=PP_ALIGN.CENTER)
    txt(s, lbl, x + 0.10, 5.90, 1.80, 0.50, size=11, color=MUTED, align=PP_ALIGN.CENTER)

add_img_file(s, ROOT / "data" / "output" / "running" / "v1" / "weights" / "compare_v1-v5.png", 7.05, 1.86, 5.70, 3.85, border=LINE)
txt(s, "图：v1 与定版权重的全网评分分布对比（曲线越宽 = 区分度越高）", 7.05, 5.82, 5.70, 0.35, size=12, color=MUTED, align=PP_ALIGN.CENTER)
txt(s, "定权说明：参照吉实（2025）AHP 分层思路；本文未做一致性比率检验，采用 16 组敏感性检验替代（全部等权方案 ρ 降至 0.8849）。", 0.58, 6.56, 12.17, 0.34, size=11.5, color=MUTED)
set_notes(s, "50 秒。权重不是拍脑袋：经历了体感初值、公开阈值定标尺、数据区分度修正三轮迭代。右图可以看到定版后分数区分度显著拉开（std 从 9.9 升到 12.4），同时与旧版秩相关 0.98；16 组单维扰动下 Spearman 最低 0.9941。")


# ==============================================================================
# P09 08 · 路线生成（55s）
# ==============================================================================
s = base_slide("08 · 路线生成", "评分转为边代价，局部精确裁剪提速 5 倍", 9, subtitle="同一副图、同一套代价函数：只换折点 / 终点规则即得环线与单行线，支持 1–42 km")

steps_p9 = [
    ("1 · 每段路有分", "评分表每段携带综合分与安全/绿化/坡度三维偏好子分 p。"),
    ("2 · 分变成代价", "低分路段最多加价 3.5 倍；回程对去程边双向再乘 RETRACE_PENALTY = 4.0。"),
    ("3 · 最短路拼环", "在 0.44–0.56×目标 环带取 8 个方向折点，去程与回程各跑一次 Dijkstra。"),
]
for i, (head, body) in enumerate(steps_p9):
    x = 0.58 + i * 4.12
    round_rect(s, x, 1.84, 3.92, 1.48, PALE if i == 1 else SOFT, LINE, 0.8)
    txt(s, head, x + 0.18, 1.96, 3.56, 0.34, size=15.5, color=INK, bold=True)
    txt(s, body, x + 0.18, 2.34, 3.56, 0.88, size=13, color=TEXT)
    if i < 2:
        chevron(s, x + 3.90, 2.32, 0.24)

round_rect(s, 0.58, 3.50, 12.17, 0.86, BG, LINE, 0.9)
txt(s, "边代价公式：", 0.82, 3.74, 1.65, 0.38, size=14.5, color=INK, bold=True)
add_img_bytes(s, MEDIA["image12.png"], 2.45, 3.58, 4.10, 0.70)
txt(s, "d 为段长，p 为偏好子分（0–100）；回程将去程边双向代价 × 4.0", 6.75, 3.75, 5.8, 0.36, size=13, color=MUTED)

round_rect(s, 0.58, 4.56, 6.20, 2.22, SOFT, LINE, 0.9)
rect(s, 0.58, 4.56, 0.10, 2.22, ORANGE)
txt(s, "两处精确裁剪：单次耗时 1.1–2.5 s  →  0.1–0.5 s", 0.84, 4.68, 5.75, 0.38, size=15.5, color=INK, bold=True)
txt(s, "• 距离场加上界：折点仅在 limit = 0.62×目标 带内寻找，带外节点记 ∞。\n• 局部子图搜索：只在起点周围半径 0.5 × 1.15 × 1.15 × 目标 ≈ 0.66×目标 的球内建子图。\n• 非近似：合法环线总长 ≤ 1.15×目标，数学上界保证不漏解（31/31 组对比一致）。", 0.84, 5.12, 5.75, 1.56, size=12.5, color=TEXT, line_spacing=1.24)

round_rect(s, 7.00, 4.56, 5.75, 2.22, SOFT, LINE, 0.9)
rect(s, 7.00, 4.56, 0.10, 2.22, GREEN)
txt(s, "防原路折返与统一框架", 7.26, 4.68, 5.30, 0.38, size=15.5, color=INK, bold=True)
txt(s, "• 为什么必须双向惩罚：只罚去程方向时，回程会直接走反向边原路返回。\n• 为什么取 ×4：实测 ×4 与 ×20 残余回撤率同约 4%，但 ×20 会大幅减少合法候选。\n• 方法出处：惩罚式替代路径一族（Abraham et al., 2013）。", 7.26, 5.12, 5.30, 1.56, size=12.5, color=TEXT, line_spacing=1.24)
set_notes(s, "50 秒。核心是把路段分转成边代价，最差贵 3.5 倍；回程双向乘 4 防原路折返。速度从 2 秒级降到 0.1-0.5 秒靠两处精确裁剪：距离场上界和 0.66×目标半径的局部子图，由三角不等式保证不漏合法解。")


# ==============================================================================
# P10 09 · 环线推荐（55s）
# ==============================================================================
s = base_slide("09 · 环线推荐", "交互输入与可解释输出（一图联动）", 10, subtitle="条件改动即时重算，右栏同步拆解总分、三条子分与实测指标")

add_img_bytes(s, MEDIA["image14.png"], 0.58, 1.84, 7.35, 4.92, border=LINE)

p10_cards = [
    ("灵活输入与即时重算", "高德在线搜索（后端转 WGS84）或地图点选；3 / 5 / 10 km 或 1–42 km 自定义；三个偏好开关一改即重算"),
    ("三条子分与实测指标", "总分 83.2「很适宜」，6 条候选可翻页；安全 / 绿化 / 坡度三条子分，树冠 65%、坡度 5.0%、设施 131 m"),
    ("透明口径与边界提示", "底注写明「匹配分由安全、绿化和平坦偏好计算」，并提示用时未计红绿灯与实测流量。"),
]
for i, (head, body) in enumerate(p10_cards):
    y = 1.84 + i * 1.68
    round_rect(s, 8.15, y, 4.60, 1.50, PALE if i == 1 else SOFT, LINE, 0.8)
    txt(s, head, 8.35, y + 0.14, 4.20, 0.34, size=15, color=INK, bold=True)
    txt(s, body, 8.35, y + 0.50, 4.20, 0.92, size=12.5, color=TEXT, line_spacing=1.22)
set_notes(s, "50 秒。合并展示了环线页的输入与输出：左边搜地点、选距离、拨偏好开关即时重算；右边看总分 83.2、1/6 候选翻页、三条偏好子分条和实测树冠/坡度/设施距离，底注清晰交代了边界。")


# ==============================================================================
# P11 10 · 单行线与热点地图（55s）
# ==============================================================================
s = base_slide("10 · 单行线与热点地图", "单行线 A→B 与全城热点筛选（演示预告）", 11, subtitle="详细交互将在汇报结束后的 15 分钟现场演示中实操展示")

# Left: Oneway
add_img_bytes(s, MEDIA["image15.png"], 0.58, 1.82, 5.90, 3.45, border=LINE)
round_rect(s, 0.58, 5.42, 5.90, 1.46, SOFT, LINE, 0.8)
rect(s, 0.58, 5.42, 0.09, 1.46, GREEN)
txt(s, "单行线 A→B：不回头的高分路径", 0.80, 5.52, 5.55, 0.32, size=15, color=INK, bold=True)
txt(s, "• 一键切换模式，地图依次点选 A / B，共用评价代价。\n• 输出长度 1.44 km、直线 1.03 km、绕行系数 1.39×。", 0.80, 5.92, 5.55, 0.86, size=12.5, color=TEXT)

# Right: Hotspot
add_img_bytes(s, MEDIA["image16.png"], 6.85, 1.82, 5.90, 3.45, border=LINE)
round_rect(s, 6.85, 5.42, 5.90, 1.46, SOFT, LINE, 0.8)
rect(s, 6.85, 5.42, 0.09, 1.46, ORANGE)
txt(s, "热点地图：2.5 km 网格与区域框选", 7.07, 5.52, 5.55, 0.32, size=15, color=INK, bold=True)
txt(s, "• 1,288 格 / 82 热点（≥65 分且样本 ≥1 km），Top20 联动六维。\n• 拖矩形 / 画圆形实时重算区域均分，Esc 复原。", 7.07, 5.92, 5.55, 0.86, size=12.5, color=TEXT)
set_notes(s, "50 秒。预告稍后现场演示的两个核心模块：左图单行线 A 到 B，重点看绕行系数 1.39×；右图热点地图，全城 1,288 个 2.5km 网格，支持矩形和圆形框选实时重算均分。")


# ==============================================================================
# P12 11 · 成果与边界（45s）
# ==============================================================================
s = base_slide("11 · 成果与边界", "已交付的算法、系统与已知边界", 12, subtitle="明确交代系统能力与模型代理假设，便于复现与后续迭代")

round_rect(s, 0.58, 1.84, 5.92, 4.92, PALE, LINE, 0.9)
txt(s, "一、算法与工程交付", 0.84, 2.02, 5.4, 0.40, size=17, color=INK, bold=True)
deliv_items = [
    ("六维评价体系", "显式权重合计 1.00，每维均可回溯到公开数据源与单调公式；45 MB 评分表一键可重建。"),
    ("统一路径引擎", "半程折返 + 双向 ×4 惩罚生成环线，共用代价得单行线；局部精确裁剪单次 0.1–0.5 s。"),
    ("全栈可运行系统", "FastAPI 13 路由 + Vue 双页签；自动化冒烟真后端 37/37、Mock 40/40 通过。"),
    ("交互与渲染性能", "视口路段 12–27 ms，拖动主线程 52 ms；支持在线地点搜索、公厕图层与 390 px 移动端。"),
]
for i, (h_txt, b_txt) in enumerate(deliv_items):
    y = 2.56 + i * 1.02
    txt(s, f"▸ {h_txt}", 0.84, y, 5.40, 0.30, size=14, color=GREEN, bold=True)
    txt(s, b_txt, 1.04, y + 0.32, 5.20, 0.62, size=12.5, color=TEXT)

round_rect(s, 6.83, 1.84, 5.92, 4.92, SOFT, LINE, 0.9)
rect(s, 6.83, 1.84, 5.92, 0.08, ORANGE)
txt(s, "二、已知边界（主动交底）", 7.09, 2.04, 5.4, 0.40, size=17, color=INK, bold=True)
limits_items = [
    ("绿化为俯视代理", "卫星树冠覆盖率与街景绿视率相关 r = 0.617，单排行道树可能被低估。"),
    ("过街主动反号", "参考步行指数反向设为减分项以保障跑步连续性，属于待实证验证假设。"),
    ("安全与信号灯缺失", "安全维度依据道路等级与主干道距离，无实测车流量，预计用时未计红绿灯等待。"),
    ("空气与设施粒度", "CHAP 1 km 年均网格仅作区域校正；设施仅算最近点距离，后续拟升级为 Ga2SFCA。"),
]
for i, (h_txt, b_txt) in enumerate(limits_items):
    y = 2.56 + i * 1.02
    txt(s, f"• {h_txt}", 7.09, y, 5.40, 0.30, size=14, color=ORANGE, bold=True)
    txt(s, b_txt, 7.29, y + 0.32, 5.20, 0.62, size=12.5, color=TEXT)
set_notes(s, "45 秒。总结交付的三类成果：算法、系统与可复算数据文档；同时主动交底四个已知边界：卫星树冠与绿视率差异、过街反号假设、无实测车流与红绿灯等待、设施仅算最近点。")


# ==============================================================================
# P13 致谢（10s）
# ==============================================================================
s = prs.slides.add_slide(BLANK)
s.background.fill.solid()
s.background.fill.fore_color.rgb = rgb(INK)
rect(s, 0, 0, 0.20, H, ORANGE)
txt(s, "谢谢各位老师", 1.15, 2.15, 11.0, 1.10, size=44, color=BG, bold=True)
txt(s, "城市慢跑 / 慢骑环境的量化评价与路线推荐系统 · 以武汉为例", 1.15, 3.38, 11.0, 0.50, size=20, color=MINT, bold=True)
rect(s, 1.15, 4.18, 1.10, 0.08, ORANGE)
txt(s, "接下来进入 15 分钟系统功能展示与现场问答", 1.15, 4.52, 11.0, 0.48, size=18, color=BG)
txt(s, "数据：OSM · SRTM · ESA WorldCover · 高德 POI（场馆与公厕）· CHAP 1 km 再分析", 1.15, 6.45, 11.0, 0.36, size=12.5, color=MINT)
set_notes(s, "10 秒。感谢老师聆听，下面切换浏览器进行功能展示并回答各位老师的问题。")

prs.save(str(OUT_PPTX))
print(f"Saved: {OUT_PPTX} ({OUT_PPTX.stat().st_size:,} bytes, {len(prs.slides)} slides)")
