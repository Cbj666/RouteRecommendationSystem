"""结课汇报 PPT · 单一入口。

从 presentation/G7项目设计-2026113.pptx 复制出新稿，重排 15 页：
  1 封面 / 2 背景 / 3 三个问题 / 4 数据 / 5 数据处理 / 6 系统架构 / 7 六维 /
  8 调参与检验 / 9 路线生成 / 10-13 产品形态（环线输入、环线结果、单行线、热点地图）/
  14 成果与边界 / 15 谢谢
产品页由原「系统设计」页复制三份得到；截图来自 data/output/ui/frontend-delivery。
"""
from __future__ import annotations

import copy
import os
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Cm, Emu, Pt

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "presentation" / "G7项目设计-2026113.pptx"
DST = Path(os.environ.get("DECK_OUT", str(ROOT / "presentation" / "G7结课汇报-20261129.pptx")))
SHOT = ROOT / "data/output/ui/frontend-delivery"
ASSETS = ROOT / "presentation" / "assets"
ASSETS.mkdir(exist_ok=True)

DARK = (21, 80, 60)
MID = (79, 143, 90)
LIGHT = (141, 186, 120)
INK = (26, 34, 31)
GRAY = (75, 90, 82)

F_REG = r"C:\Windows\Fonts\msyh.ttc"
F_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(F_BOLD if bold else F_REG, size)


# ------------------------------------------------------------------ 图形素材
def wrap_text(d: ImageDraw.ImageDraw, text: str, f, width: float) -> list[str]:
    tokens, buf = [], ""
    for ch in text:
        if ch.isascii() and (ch.isalnum() or ch in "._/*-→°"):
            buf += ch
            continue
        if buf:
            tokens.append(buf)
            buf = ""
        tokens.append(ch)
    if buf:
        tokens.append(buf)
    lines, line = [], ""
    for tok in tokens:
        if d.textlength(line + tok, font=f) > width and line:
            lines.append(line)
            line = tok.lstrip()
        else:
            line += tok
    if line:
        lines.append(line)
    return lines


def make_arch(path: Path) -> None:
    W, H = 2920, 1123
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    bands = [
        ("界面层", DARK, [
            ("Vue 3 · 两个页签", "环线推荐 / 热点地图；路线、六维指标与热点网格都在同一张底图上"),
            ("交互", "搜索选点 · 地图点选 · 单行线 A→B · 矩形 / 圆形区域筛选"),
            ("移动端", "390 / 320 px 无横向溢出；拖动只改 transform，松手落 viewBox"),
        ]),
        ("服务层", MID, [
            ("FastAPI · 13 路由", "/api/segments · /routes · /places/search · /hotspot · /toilets"),
            ("缓存与压缩", "视口路段走 0.01° 预切索引 + LRU + ETag/304；gzip 只压一次"),
            ("静态兜底", "public/geo/* 由 sync-geo.mjs 从 data/output 复制，不入库"),
        ]),
        ("计算层", LIGHT, [
            ("running.py", "代价 = 距离 × (1 + (100 − 子分) / 40)；环线 / 单行线"),
            ("segment_tiles.py", "每段预序列化、坐标 5 位；basic 只出 osm_id / score / grade"),
            ("build_*.py", "坡度 · 树冠 · 空气 · 六维评分 · 2.5 km 热点网格（离线）"),
        ]),
        ("数据层", (176, 205, 165), [
            ("segments.gpkg", "9.1 万段 · 六维评分 0–100 · 分档 35 / 50 / 65 / 80"),
            ("grid.json", "1,288 格 / 82 个热点（2.5 km，按长度加权）"),
            ("原始数据 12 GB", "SRTM · WorldCover · OSM · 高德 POI（raw 不入库）"),
        ]),
    ]
    margin, band_h, gap, label_w, box_gap = 22, 250, 28, 54, 18
    f_title, f_body = font(33, bold=True), font(25)
    for i, (name, color, boxes) in enumerate(bands):
        y = margin + i * (band_h + gap)
        d.rounded_rectangle([margin, y, margin + label_w, y + band_h], radius=10, fill=color)
        lab = Image.new("RGBA", (band_h - 16, label_w - 10), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lab)
        f = font(31, bold=True)
        ld.text(((lab.width - ld.textlength(name, font=f)) / 2, (lab.height - 30) / 2 - 2), name,
                font=f, fill="white")
        rot = lab.rotate(90, expand=True)
        img.paste(rot, (margin + 6, y + 8), rot)

        inner_x = margin + label_w + 16
        inner_w = W - margin - inner_x
        box_w = (inner_w - box_gap * 2) / 3
        for j, (title, desc) in enumerate(boxes):
            bx = inner_x + j * (box_w + box_gap)
            d.rounded_rectangle([bx, y + 14, bx + box_w, y + band_h - 14], radius=12,
                                fill="white", outline=(207, 220, 201), width=2)
            lines = wrap_text(d, desc, f_body, box_w - 40)[:3]
            block_h = 52 + len(lines) * 36
            ty = y + (band_h - block_h) / 2 + 4
            d.text((bx + 20, ty), title, font=f_title, fill=INK)
            for k, ln in enumerate(lines):
                d.text((bx + 20, ty + 52 + k * 36), ln, font=f_body, fill=GRAY)
        if i < len(bands) - 1:
            ax = inner_x + inner_w / 2
            ay0, ay1 = y + band_h + 2, y + band_h + gap - 2
            d.line([ax, ay0, ax, ay1 - 7], fill=(140, 155, 145), width=3)
            d.polygon([(ax - 7, ay1 - 9), (ax + 7, ay1 - 9), (ax, ay1)], fill=(140, 155, 145))
            d.text((ax + 16, ay0 + gap / 2 - 15), ["HTTP · JSON", "调用", "读"][i],
                   font=font(20), fill=(120, 135, 125))
    img.save(path, "PNG")


ARCH = ASSETS / "arch-layers.png"
make_arch(ARCH)

# ------------------------------------------------------------------ PPT 工具
def walk(shapes):
    for sh in shapes:
        if sh.shape_type == 6:
            yield from walk(sh.shapes)
        else:
            yield sh


def cm(v) -> float:
    return round(Emu(int(v)).cm, 2)


def all_shapes(slide):
    return list(walk(slide.shapes))


def set_text(shape, text: str, size_pt: float | None = None):
    tf = shape.text_frame
    tf.word_wrap = True
    para = tf.paragraphs[0]
    runs = para.runs
    if runs:
        runs[0].text = text
        for r in runs[1:]:
            r._r.getparent().remove(r._r)
        target = runs[0]
    else:
        target = para.add_run()
        target.text = text
    if size_pt:
        target.font.size = Pt(size_pt)


def replace_text(slide, old: str, new: str) -> bool:
    hit = False
    for sh in all_shapes(slide):
        if not hasattr(sh, "text_frame"):
            continue
        for para in sh.text_frame.paragraphs:
            for run in para.runs:
                if old in run.text:
                    run.text = run.text.replace(old, new)
                    hit = True
    return hit


def set_at(slide, left: float, top: float, text: str, size_pt: float | None = None, tol=0.45) -> bool:
    for sh in all_shapes(slide):
        if not hasattr(sh, "text_frame"):
            continue
        if abs(cm(sh.left) - left) <= tol and abs(cm(sh.top) - top) <= tol:
            set_text(sh, text, size_pt)
            return True
    return False


def named(slide, name: str):
    for sh in all_shapes(slide):
        if sh.name == name:
            return sh
    return None


def bold_block(slide, left: float, top: float, text: str, size_pt: float, width: float | None = None):
    assert set_at(slide, left, top, text, size_pt=size_pt, tol=0.35), (left, top, text[:12])
    if width:
        sh = None
        for cand in all_shapes(slide):
            if abs(cm(cand.left) - left) <= 0.35 and abs(cm(cand.top) - top) <= 0.35:
                sh = cand
        if sh is not None:
            sh.width = Cm(width)


def note_below(slide, text: str, top: float, left: float = 1.68, width: float = 11.6, size=10.5):
    box = slide.shapes.add_textbox(Cm(left), Cm(top), Cm(width), Cm(0.8))
    box.name = "page-note"
    tf = box.text_frame
    tf.word_wrap = True
    run = tf.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.color.rgb = RGBColor(0x5B, 0x6B, 0x62)


# ------------------------------------------------------------------ 1. 复制 + 重排

# ------------------------------------------------------------------ 1. 复制 + 重排
DST.write_bytes(SRC.read_bytes())
prs = Presentation(str(DST))

# 原序：0 封面 1 背景 2 三问 3 数据 4 架构 5 产品 6 GIS 7 六维 8 调参 9 路线 10 结论 11 成果 12 谢谢
# 新序：0 1 2 3 6 4 7 8 9 | 4 张自建产品页 | 11 12；原「产品/结论」两页不再引用
ORDER = [0, 1, 2, 3, 6, 4, 7, 8, 9, 11, 12]
sld_ids = list(prs.slides._sldIdLst)
for sid in sld_ids:
    prs.slides._sldIdLst.remove(sid)
for i in ORDER:
    prs.slides._sldIdLst.append(sld_ids[i])
for drop in (sld_ids[5], sld_ids[10]):
    prs.part.drop_rel(drop.rId)
prs.save(str(DST))


def add_blank():
    """每次重开文件再加一页，避免同一会话里 partname 重复。"""
    deck = Presentation(str(DST))
    layout = next(l for l in deck.slide_layouts if "Blank" in l.name)
    deck.slides.add_slide(layout)
    deck.save(str(DST))


for _ in range(4):
    add_blank()

prs = Presentation(str(DST))
ids = list(prs.slides._sldIdLst)
new_ids = ids[-4:]
for sid in new_ids:
    prs.slides._sldIdLst.remove(sid)
ordered = list(prs.slides._sldIdLst)
for offset, sid in enumerate(new_ids):
    ordered.insert(9 + offset, sid)
for sid in list(prs.slides._sldIdLst):
    prs.slides._sldIdLst.remove(sid)
for sid in ordered:
    prs.slides._sldIdLst.append(sid)

slides = list(prs.slides)
assert len(slides) == 15, len(slides)

assert len(slides) == 15, len(slides)

# ------------------------------------------------------------------ 2. 固定页文字
cover = slides[0]
replace_text(cover, "9.1 万段路网 · 4.7 万公里 · 六维评分 · 一次点击生成闭环",
             "9.1 万段路网 · 六维评分 · 环线 / 单行线 · 两个页签可交互")
for sh in all_shapes(cover):
    if "汇报小组" in (getattr(sh, "text", "") or ""):
        sh.text_frame.text = "结课汇报 · G7\n2026 年 11 月"
        for para in sh.text_frame.paragraphs:
            for run in para.runs:
                run.font.size = Emu(int(13 * 12700))

data_slide = slides[3]
assert set_at(data_slide, 9.98, 12.51, "1 km · 2024", tol=0.3)
assert set_at(data_slide, 15.75, 12.51, "年均 PM2.5 / NO2，空气维度", tol=0.3)

gis = slides[4]
replace_text(gis, "06 · GIS 处理", "04 · 数据处理")
for sh in all_shapes(gis):
    if abs(cm(sh.left) - 1.65) < 0.3 and abs(cm(sh.top) - 1.59) < 0.3:
        set_text(sh, "数据处理：从 12 GB 到一张评分表", 34)
        sh.width = Cm(21.0)
    if abs(cm(sh.left) - 23.09) < 0.3 and abs(cm(sh.top) - 9.91) < 0.3:
        sh.text_frame.text = "权重合计 1.00\n按 35/50/65/80 分档"
        for para in sh.text_frame.paragraphs:
            for run in para.runs:
                run.font.size = Emu(int(12 * 12700))

arch = slides[5]
replace_text(arch, "04 · 系统架构", "05 · 系统架构")
replace_text(arch, "四个向下依赖的层次", "数据、计算、服务、交互四层，前端不读 data/")
for sh in all_shapes(arch):
    if sh.name == "p05-img-02":
        sh._element.getparent().remove(sh._element)
arch.shapes.add_picture(str(ARCH), Cm(1.69), Cm(4.62), Cm(30.48), Cm(11.72))

six = slides[6]
replace_text(six, "07 · 评价算法", "06 · 评价算法")
for (x, y), txt in {
    (8.5, 5.9): "权重 0.36", (18.7, 5.8): "权重 0.26", (29.0, 4.2): "权重 0.06",
    (29.0, 8.7): "权重 0.15", (18.7, 10.4): "权重 0.06", (29.0, 13.2): "权重 0.11",
}.items():
    assert set_at(six, x, y, txt), (x, y)
for sh in all_shapes(six):
    if "指标分层参照" in (getattr(sh, "text", "") or ""):
        sh.text_frame.text = (
            "文献：指标分层参照刘信知、孙帅（2025）；树冠用卫星覆盖率而非街景绿视率，"
            "两者相关 r = 0.617（高时雨、骆杰轩，2026）。\n"
            "v2 口径（2026-11 定版）：权重合计 1.00，score 即六维加权平均；分档 35 / 50 / 65 / 80。"
        )
        sh.height = Cm(1.75)
        for para in sh.text_frame.paragraphs:
            for run in para.runs:
                run.font.size = Emu(int(9.5 * 12700))
                run.font.color.rgb = RGBColor(0x5B, 0x6B, 0x62)

tune = slides[7]
replace_text(tune, "08 · 调参与检验", "07 · 调参与检验")
replace_text(tune, "权重迭代方案", "从 0.95 到 1.00：权重、分档与稳定性")
for y, txt in {6.8: "0.36", 7.5: "0.26", 8.3: "0.06", 9.0: "0.15", 9.8: "0.06", 10.6: "0.11", 11.3: "1.00"}.items():
    assert set_at(tune, 25.8, y, txt), y
for sh in all_shapes(tune):
    if "文献：定权思路参照吉实" in (getattr(sh, "text", "") or ""):
        set_text(sh, "文献：定权思路参照吉实（2025）的 AHP + 专家咨询；本文未做一致性检验，用 16 组敏感性检验替代。"
                     "v2 定版后全网 std 9.9→12.4，与 v1 秩相关 0.98、前 10% 重合 0.87。")

route = slides[8]
replace_text(route, "09 · 路线生成", "08 · 路线生成")
for sh in all_shapes(route):
    if "同一副图" in (getattr(sh, "text", "") or ""):
        set_text(sh, "同一副图、同一套代价函数：环线与单行线只差折点 / 终点规则，目标 1–42 km 任意整千米，单次 0.1–0.5 s。", 9.5)
        sh.top = Cm(16.95)
        sh.height = Cm(0.55)

# ------------------------------------------------------------------ 3. 四个产品页


# ------------------------------------------------------------------ 3. 四个产品页（Blank 版式自建，避免复制模板页带来的 partname 冲突）
PRODUCT = [
    dict(
        eyebrow="09 · 环线推荐",
        title="定起点、选偏好：开关一动就重算",
        caption="环线页：搜索与参数",
        blocks=[
            ("搜索或地图点选", "高德在线搜索（后端转 WGS84）或直接点图；也可点「地图选点」重选。"),
            ("目标距离", "3 / 5 / 10 km 三个档位，也可填 1–42 km 任意整千米。"),
            ("三个偏好开关", "绿荫滨水、避开主干道、尽量平坦；改动立即重算，不用手动刷新。"),
        ],
        note="起点 114.3547, 30.5342；搜索结果带编号标记，选中后地图自动缩放到路线范围。",
        shot="place-search.png",
    ),
    dict(
        eyebrow="09 · 环线推荐",
        title="一条环线，给出总分与六项实测指标",
        caption="环线页：结果与地图",
        blocks=[
            ("总分与分档", "83.2 / 100「很适宜」；同一目标距离可翻 1/6 条候选，按分数排序。"),
            ("六维与实测", "安全 / 绿化 / 坡度三条子分条，配树冠 65%、坡度 5.0%、设施 131 m。"),
            ("为什么是这个分数", "右下角写明「匹配分由安全、绿化、平坦偏差计算」，并列出未计入的红绿灯与实测流量。"),
        ],
        note="路线闭合回起点；图上「起」标记即起点，路线颜色对应评分分档。",
        shot="loop-zoomed.png",
    ),
    dict(
        eyebrow="10 · 单行线",
        title="单行线 A→B：把「不回头」写进选点规则",
        caption="单行线模式：两点选点",
        blocks=[
            ("一键切模式", "左栏「环线 / 单行线 A→B」切换，评分与代价函数完全共用。"),
            ("两张点卡", "点地图重选终点 B，点 A 卡重选起点；提示语会跟随当前选点状态变化。"),
            ("结果口径", "路线长度 1.44 km、直线距离 1.03 km、绕行系数 1.39×、预计用时 9 min。"),
        ],
        note="单行线不设目标距离，「以终点为准」会提示实际距离与目标距离的偏差。",
        shot="oneway-ab.png",
    ),
    dict(
        eyebrow="11 · 热点地图",
        title="全城 1,288 格：把评分铺成一张热点地图",
        caption="热点页：网格 + 区域筛选",
        blocks=[
            ("1,288 格 / 82 热点", "2.5 km 网格，按路段长度加权；≥65 分且样本 ≥1 km 记为热点。"),
            ("榜单与六维", "Top20 点选联动地图与右侧六维明细，「以此处为起点」回填环线页。"),
            ("区域筛选", "拖矩形或拉圆形，实时给出「区域内 71 格 · 1 热点 · 均分 50.8」，Esc 清除。"),
        ],
        note="网格由离线脚本算好放在本地 JSON，前端只做筛选与渲染，不读 data/。",
        shot="hotspot-center.png",
    ),
]


def text_box(slide, left, top, width, height, text, size, bold=False, color=INK,
             align=None):
    box = slide.shapes.add_textbox(Cm(left), Cm(top), Cm(width), Cm(height))
    tf = box.text_frame
    tf.word_wrap = True
    run = tf.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(*color)
    if align is not None:
        tf.paragraphs[0].alignment = align
    return box


def build_product_page(page, cfg):
    text_box(page, 1.68, 0.80, 6.0, 0.6, cfg["eyebrow"], 10.5, True, DARK)
    text_box(page, 1.65, 1.55, 21.4, 1.6, cfg["title"], 30, True, INK)
    line = page.shapes.add_connector(1, Cm(1.69), Cm(4.09), Cm(30.48), Cm(4.09))
    line.line.color.rgb = RGBColor(0xCF, 0xDC, 0xC9)
    line.line.width = Pt(0.75)
    text_box(page, 13.76, 4.12, 8.2, 0.4, cfg["caption"], 10, False, (0x6B, 0x74, 0x70))

    tops = [(4.9, 5.86), (8.4, 9.36), (11.9, 12.86)]
    for (head_top, desc_top), (head, desc) in zip(tops, cfg["blocks"]):
        text_box(page, 1.67, head_top, 6.4, 0.7, head, 15, True, INK)
        text_box(page, 1.68, desc_top, 7.3, 1.2, desc, 11.5, False, GRAY)

    text_box(page, 1.68, 15.45, 11.5, 0.9, cfg["note"], 10.5, False, (0x5B, 0x6B, 0x62))
    img = SHOT / cfg["shot"]
    if not img.exists():
        img = ASSETS / cfg["shot"]
    page.shapes.add_picture(str(img), Cm(14.08), Cm(5.13), Cm(17.78), Cm(11.11))

    text_box(page, 1.68, 17.80, 12.0, 0.5,
             "城市慢跑 / 慢骑环境适宜性评价与路线推荐 · 武汉", 9.5, False, (0x6B, 0x74, 0x70))


for page, cfg in zip(slides[9:13], PRODUCT):
    build_product_page(page, cfg)


# ------------------------------------------------------------------ 3b. P3 换图、P9 右侧裁剪说明
def replace_picture(slide, name: str, path: Path, left: float, top: float, width: float, height: float):
    old = named(slide, name)
    if old is not None:
        old._element.getparent().remove(old._element)
    slide.shapes.add_picture(str(path), Cm(left), Cm(top), Cm(width), Cm(height))


replace_picture(slides[2], "p03-img-05", ASSETS / "p3-routes.png", 8.10, 8.20, 17.66, 9.20)

# 路线页右侧：把「距离场上界 + 局部子图」两处裁剪讲清楚
text_box(slides[8], 20.55, 4.85, 10.8, 0.7, "两处裁剪，把单次算到 0.1–0.5 s", 15, True, INK)
lines = [
    ("距离场加上界", "折点只从 limit = 0.62×目标 的带内取，带外节点的距离记成 ∞，不再参与比较。"),
    ("最短路只跑局部子图", "在起点周围半径 0.5×1.15×目标 ≈ 0.66×目标 的球内建子图，不再全图搜索。"),
    ("为什么不会漏解", "合法环线总长 ≤ 1.15×目标，环上任一点到起点的直线距离不超过总长一半。"),
]
y = 5.85
for head, desc in lines:
    text_box(slides[8], 20.55, y, 10.8, 0.5, head, 11.5, True, DARK)
    text_box(slides[8], 20.55, y + 0.55, 10.8, 0.9, desc, 10.5, False, GRAY)
    y += 1.85
text_box(slides[8], 20.55, 11.35, 10.8, 0.6, "1.1–2.5 s  →  0.1–0.5 s", 13, True, DARK)
text_box(slides[8], 20.55, 12.15, 10.8, 1.2,
         "正确性靠距离上界保证，不是近似；LENGTH_HIGH 与半径是绑定关系，改长度容差要同步改半径。",
         10, False, (0x5B, 0x6B, 0x62))

# ------------------------------------------------------------------ 4. 成果与边界
result = slides[13]
replace_text(result, "11 · 创新点与预期成果", "13 · 成果与边界")
replace_text(result, "算法清单与两项预期成果", "已经交付的算法、系统与已知边界")
replace_text(result, "六个维度、六条公式、六个数据源，逐段都能回溯。",
             "六维加权平均：权重显式，每一维都能回溯到一条公式与一个数据源。")
replace_text(result, "半程折返选折点，回程对去程边双向四倍加价，把单程最短路转成闭环。",
             "环线 + 单行线：同一代价函数，只换折点与终点规则；单次 0.1–0.5 s。")
replace_text(result, "预期成果", "交付物")
assert set_at(result, 21.35, 5.94, "一、可运行的系统", tol=0.3)
assert set_at(result, 21.35, 7.35,
              "FastAPI 13 路由 + Vue 两页签；环线 / 单行线、在线搜索、热点与区域筛选；37/37、40/40。",
              size_pt=9.5, tol=0.3)
assert set_at(result, 21.35, 9.66, "二、可复算的数据与文档", tol=0.3)
assert set_at(result, 21.35, 10.97,
              "segments.gpkg 与 grid.json 可一键重建；接口契约 v1.5、数据字典与交接文档齐全。",
              size_pt=9.5, tol=0.3)
for sh in all_shapes(result):
    t = getattr(sh, "text", "") or ""
    if t[:9] in ("FastAPI 13", "segments.") or "可运行的系统" in t or "可复算的数据与文档" in t:
        if sh.width <= Cm(6.8):
            sh.width = Cm(10.4)

# 左栏补第三条：空间结论（复制 01/02 的排版）
def add_text(slide, left, top, width, height, text, size, bold=False, color=INK):
    box = slide.shapes.add_textbox(Cm(left), Cm(top), Cm(width), Cm(height))
    tf = box.text_frame
    tf.word_wrap = True
    run = tf.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(*color)
    return box


add_text(result, 1.68, 13.32, 1.0, 0.5, "03", 11, True, (0x9F, 0xC5, 0xAE))
add_text(result, 2.57, 13.26, 4.2, 0.6, "空间结论", 15, True)
add_text(result, 2.58, 14.2, 13.4, 1.2,
         "50 个起点 × 5 km：东湖—沙湖—南湖 68–75 分最高；相邻 3 km 起点中位差 8 分，起点比路线更决定分数。",
         10.5, False, GRAY)

limit = result.shapes.add_textbox(Cm(1.7), Cm(16.35), Cm(28.6), Cm(0.9))
limit.name = "limits"
tf = limit.text_frame
tf.word_wrap = True
run = tf.paragraphs[0].add_run()
run.text = ("已知边界：无路段车流量；树冠用卫星覆盖率（与街景绿视率相关 r=0.617）；CHAP 1 km 只做区域校正；"
            "设施只算最近点。工程侧：视口路段 5–27 ms、拖动主线程 52 ms。")
run.font.size = Pt(9.5)
run.font.color.rgb = RGBColor(0x5B, 0x6B, 0x62)

# 产品页（自建）补页码
for idx, page in enumerate(slides[9:13], start=10):
    text_box(page, 30.20, 17.80, 2.00, 0.5, f"{idx:02d} / 15", 9.5, False,
             (0x6B, 0x74, 0x70), align=PP_ALIGN.RIGHT)

# ------------------------------------------------------------------ 5. 页码
PAGE_RE = re.compile(r"^\s*\d{2}\s*/\s*\d{2}\s*$")
for i, slide in enumerate(prs.slides, start=1):
    for sh in all_shapes(slide):
        if PAGE_RE.match((getattr(sh, "text", "") or "").strip()):
            set_text(sh, f"{i:02d} / 15")

# ------------------------------------------------------------------ 6. 备注
NOTES = [
    "20 秒。定位：经验问题 → 可计算、可解释、可复现；已上线两页签 + 13 接口。",
    "50 秒。三个事实：路线决定体验；场地供给充足；现有 App 只给轨迹与收藏、不解释。",
    "45 秒。Q1 量化 → Q2 组织成闭环 → Q3 可拆解、可调、可复算。",
    "60 秒。五类公开数据；12 GB 不入库、45 MB 派生表可重建；WGS84 + EPSG:32650。",
    "55 秒。六步流水线，重点讲可复算；权重合计 1.00、分档 35/50/65/80。",
    "65 秒。四层向下依赖，前端不读 data/；13 路由 + 预切索引 + 静态兜底。",
    "90 秒。六维逐条讲公式与数据源；合计 1.00，score 即加权平均。",
    "70 秒。0.95→1.00 的来历；16 组扰动；ρ 0.98、前 10% 重合 0.87；std 9.9→12.4。",
    "75 秒。代价公式与回程 ×4；折点 + 两次 Dijkstra；1–42 km，单次 0.1–0.5 s。",
    "70 秒。环线输入：搜索 / 点选、距离档位、三个偏好开关（现场可点一下开关看分数变化）。",
    "70 秒。环线结果：总分、六维子分条、候选翻页；说明「为什么是这个分数」的文案在哪。",
    "60 秒。单行线：切模式、A/B 两张卡、绕行系数与用时；强调不回头。",
    "70 秒。热点：1,288 格 / 82 热点、榜单联动、矩形 / 圆形区域筛选（现场画一个框）。",
    "60 秒。交付物与边界；补一句性能数字与空间结论。",
    "10 秒。致谢后切浏览器走演示脚本。",
]
assert len(NOTES) == len(prs.slides)
for slide, text in zip(prs.slides, NOTES):
    slide.notes_slide.notes_text_frame.text = text

prs.save(str(DST))
print("saved", DST, "slides:", len(prs.slides))



