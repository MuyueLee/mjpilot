#!/usr/bin/env python3
"""生成启动图标（牌面与牌背已改用 mjpilot-tiles-v1 素材包，不再由本脚本生成）。

用法：python3 tools/gen_assets.py [字体路径]
默认使用 Noto Serif CJK SC（Bold）；也可指定任意含中文字形的 TTC/TTF/OTF。

v0.6.2-android.3 重绘：条子改为传统的「竹节」画法（白色竹芯 + 绿/红描边 + 两侧竹节凸起），
1 条为幺鸡，5/7/9 条的竹节带红色；8 条采用川麻常见的 W/M 连笔。整体以 3 倍超采样绘制后缩小，
边缘更平滑。筒子 / 万字同步去掉角标数字，牌面加了一条绿色底边（更像实体牌）。
"""
import os
import sys
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DRAW = os.path.join(ROOT, 'app/src/main/res/drawable-nodpi')

_DEFAULT_FONTS = [
    '/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc',
    '/tmp/notoext/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc',
    '/usr/share/fonts/truetype/noto/NotoSerifCJK-Bold.ttc',
]
FONT_PATH = sys.argv[1] if len(sys.argv) > 1 else next(
    (p for p in _DEFAULT_FONTS if os.path.exists(p)), _DEFAULT_FONTS[0])
FONT_INDEX = 2

SS = 3                      # 超采样倍数
CW, CH = 180, 240           # 设计尺寸（贴图里每张牌的像素）
W, H = CW * SS, CH * SS

INK = (34, 52, 84, 255)
RED = (176, 42, 36, 255)
GREEN = (24, 118, 62, 255)
GREEN_D = (10, 62, 32, 255)
BAMBOO_RED = (176, 40, 32, 255)
BAMBOO_RED_D = (96, 22, 16, 255)
WHITE_CORE = (255, 250, 236, 255)
BLUE = (30, 92, 158, 255)
BLUE_D = (18, 58, 104, 255)
GOLD = (214, 178, 106, 255)


def S(v):
    return int(round(v * SS))


def font(size):
    return ImageFont.truetype(FONT_PATH, S(size), index=FONT_INDEX)


# ---------------------------------------------------------------- 基础绘制
def rr(d, box, rad=0.0, fill=None, outline=None, width=0.0):
    x0, y0, x1, y1 = (S(v) for v in box)
    if outline is not None and width > 0:
        w = max(1, S(width))
        d.rounded_rectangle([x0, y0, x1, y1], radius=S(rad), fill=fill,
                            outline=outline, width=w)
    else:
        d.rounded_rectangle([x0, y0, x1, y1], radius=S(rad), fill=fill)


def ell(d, box, fill=None, outline=None, width=0.0):
    x0, y0, x1, y1 = (S(v) for v in box)
    if outline is not None and width > 0:
        d.ellipse([x0, y0, x1, y1], fill=fill, outline=outline, width=max(1, S(width)))
    else:
        d.ellipse([x0, y0, x1, y1], fill=fill)


def poly(d, pts, fill=None, outline=None, width=0.0):
    p = [(S(x), S(y)) for x, y in pts]
    if outline is not None and width > 0:
        d.polygon(p, fill=fill, outline=outline, width=max(1, S(width)))
    else:
        d.polygon(p, fill=fill)


def line(d, pts, fill, width):
    d.line([(S(x), S(y)) for x, y in pts], fill=fill, width=max(1, S(width)), joint='curve')


def centered(d, xy, text, fnt, fill, stroke=0.0, stroke_fill=None):
    x, y = S(xy[0]), S(xy[1])
    sw = S(stroke)
    bb = d.textbbox((0, 0), text, font=fnt, stroke_width=sw)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text((x - tw / 2 - bb[0], y - th / 2 - bb[1]), text, font=fnt, fill=fill,
           stroke_width=sw, stroke_fill=stroke_fill)


# ---------------------------------------------------------------- 牌坯
def tile_base():
    """象牙白牌面 + 细边框 + 底部深绿边（实体牌感）。"""
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    # 垂直渐变（顶部亮 → 底部略暖）
    grad = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(H):
        t = y / (H - 1)
        gd.line([(0, y), (W, y)],
                fill=(int(254 - 10 * t), int(252 - 18 * t), int(243 - 36 * t), 255))
    mask = Image.new('L', (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1], radius=S(22), fill=255)
    im.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(im)
    # 底部绿色边条（裁进圆角里）
    lip = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lip)
    ld.rectangle([0, S(226), W, H], fill=(34, 128, 76, 255))
    ld.rectangle([0, S(222), W, S(226)], fill=(70, 160, 104, 120))
    im.paste(lip, (0, 0), mask)
    d = ImageDraw.Draw(im)

    # 边框 + 内侧高光
    rr(d, (0, 0, CW - 1, CH - 1), 22, outline=(120, 92, 44, 255), width=5.5)
    rr(d, (7, 7, CW - 8, CH - 8), 16, outline=(255, 255, 255, 170), width=1.6)
    # 顶部柔光
    rr(d, (20, 12, CW - 20, 30), 9, fill=(255, 255, 255, 46))
    return im


# ---------------------------------------------------------------- 筒子
def pip(d, cx, cy, r, base, dark):
    ell(d, (cx - r, cy - r, cx + r, cy + r), fill=dark)
    ell(d, (cx - r + 3, cy - r + 3, cx + r - 3, cy + r - 3), fill=base)
    ell(d, (cx - r * 0.56, cy - r * 0.56, cx + r * 0.56, cy + r * 0.56),
        fill=(246, 250, 254, 255))
    ell(d, (cx - r * 0.26, cy - r * 0.26, cx + r * 0.26, cy + r * 0.26), fill=base)
    # 高光点
    ell(d, (cx - r * 0.62, cy - r * 0.62, cx - r * 0.34, cy - r * 0.34),
        fill=(255, 255, 255, 190))


TONG_POS = {
    1: [(90, 118)],
    2: [(90, 74), (90, 166)],
    3: [(58, 64), (90, 108), (122, 152)],
    4: [(56, 72), (124, 72), (56, 160), (124, 160)],
    5: [(56, 66), (124, 66), (90, 116), (56, 166), (124, 166)],
    6: [(56, 64), (124, 64), (56, 128), (124, 128), (56, 192), (124, 192)],
    7: [(52, 46), (88, 72), (124, 98), (64, 142), (116, 142), (64, 194), (116, 194)],
    8: [(52, 56), (128, 56), (52, 108), (128, 108), (52, 160), (128, 160), (52, 212), (128, 212)],
    9: [(50, 58), (90, 58), (130, 58), (50, 130), (90, 130), (130, 130), (50, 202), (90, 202), (130, 202)],
}
TONG_R = {1: 48, 2: 33, 3: 25, 4: 25, 5: 24, 6: 22, 7: 20, 8: 19, 9: 19}


def build_tong(rank):
    im = tile_base()
    d = ImageDraw.Draw(im)
    pos = TONG_POS[rank]
    r = TONG_R[rank]
    if rank == 1:
        cx, cy = pos[0]
        ell(d, (cx - r, cy - r, cx + r, cy + r), fill=BLUE_D)
        ell(d, (cx - r + 6, cy - r + 6, cx + r - 6, cy + r - 6), fill=BLUE)
        ell(d, (cx - r * 0.55, cy - r * 0.55, cx + r * 0.55, cy + r * 0.55),
            fill=(242, 248, 255, 255))
        ell(d, (cx - r * 0.26, cy - r * 0.26, cx + r * 0.26, cy + r * 0.26), fill=BLUE)
    else:
        for (x, y) in pos:
            pip(d, x, y, r, BLUE, BLUE_D)
    return im


# ---------------------------------------------------------------- 条子
def bamboo(d, cx, cy, w, h, red=False):
    """竹节：直杆 + 两侧竹节凸起；白芯、绿（或红）边。"""
    dark = BAMBOO_RED_D if red else GREEN_D
    mid = BAMBOO_RED if red else GREEN
    body_w = w * 0.62
    bh = h * 0.20

    def shape(col, grow):
        rr(d, (cx - body_w / 2 - grow, cy - h / 2 - grow,
               cx + body_w / 2 + grow, cy + h / 2 + grow), body_w * 0.46, fill=col)
        for ty in (-0.21 * h, 0.21 * h):
            for sx in (-1, 1):
                if sx > 0:
                    box = (cx + body_w / 2 - 2, cy + ty - bh / 2 - grow,
                           cx + w / 2 + grow, cy + ty + bh / 2 + grow)
                else:
                    box = (cx - w / 2 - grow, cy + ty - bh / 2 - grow,
                           cx - body_w / 2 + 2, cy + ty + bh / 2 + grow)
                rr(d, box, bh * 0.48, fill=col)

    shape(dark, 1.7)
    shape(mid, 0.0)
    rr(d, (cx - w * 0.12, cy - h * 0.32, cx + w * 0.12, cy + h * 0.32),
       w * 0.12, fill=WHITE_CORE)


def zigzag(d, pts, outline_w=21.0, mid_w=14.0, core_w=6.0):
    """8 条的 W/M 连笔：深绿描边 → 绿色主体 → 白色竹芯，端点圆头。"""
    for col, wd in ((GREEN_D, outline_w), (GREEN, mid_w), (WHITE_CORE, core_w)):
        line(d, pts, col, wd)
        for (x, y) in (pts[0], pts[-1]):
            rr(d, (x - wd / 2, y - wd / 2, x + wd / 2, y + wd / 2), wd / 2, fill=col)


import math


def ellipse_poly(cx, cy, rx, ry, rot=0.0, steps=48):
    out = []
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)
    for i in range(steps):
        t = 2 * math.pi * i / steps
        x, y = rx * math.cos(t), ry * math.sin(t)
        out.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return out


def bird_1tiao(d):
    """幺鸡：线条画的小鸟（绿线白底、红眼），参考传统「幺鸡」牌面。

    —— 头 + 冠羽 + 喙 + 红眼；身上竖条纹；两侧卷翅；一根横杆两端各一个圆珠；
    尾巴是几根细长的羽毛。全部用绿描边 + 白填充（细线条风格）。
    """
    G = GREEN
    W = WHITE_CORE
    lw = 4.2

    # 尾羽（四根细长叶形，从身体下方垂下）
    for cx, cy, rx, ry, rot in ((84, 170, 4.6, 40, -4), (92, 172, 4.8, 42, 1),
                                (101, 170, 4.6, 40, 6), (110, 164, 4.4, 36, 12)):
        poly(d, ellipse_poly(cx, cy, rx, ry, rot), fill=W, outline=G, width=3.4)
    # 左下的一撇（尾羽/脚）
    poly(d, ellipse_poly(60, 142, 3.4, 17, -48), fill=W, outline=G, width=3.2)

    # 身体（上宽下窄）
    poly(d, [(68, 70), (112, 70), (111, 108), (100, 128), (80, 128), (69, 108)],
         fill=W, outline=G, width=lw)
    # 身上竖条纹
    for x in (82, 90, 98):
        line(d, [(x, 84), (x, 112)], G, 3.0)

    # 两侧卷翅（细长椭圆，套在身体两侧）
    poly(d, ellipse_poly(59, 96, 8.5, 24, -12), fill=W, outline=G, width=3.8)
    poly(d, ellipse_poly(121, 96, 8.5, 24, 12), fill=W, outline=G, width=3.8)

    # 横杆 + 两端圆珠
    line(d, [(44, 118), (73, 118)], G, 3.6)
    line(d, [(107, 118), (136, 118)], G, 3.6)
    ell(d, (23, 107, 45, 129), fill=W, outline=G, width=lw)
    ell(d, (135, 107, 157, 129), fill=W, outline=G, width=lw)

    # 头（略圆的方形/圆形）
    poly(d, ellipse_poly(90, 53, 21, 20, 0), fill=W, outline=G, width=lw)
    # 冠羽：两撮
    poly(d, [(74, 40), (70, 24), (82, 33), (86, 20), (92, 34)],
         fill=G, outline=G, width=1.5)
    # 喙（朝左的小三角 + 下喙线）
    poly(d, [(71, 52), (46, 58), (71, 64)], fill=W, outline=G, width=3.6)
    line(d, [(50, 60), (68, 58)], G, 2.2)
    # 红眼 + 白点
    ell(d, (82, 47, 97, 62), fill=(214, 46, 38, 255), outline=G, width=1.6)
    ell(d, (85, 50, 91, 56), fill=(255, 255, 255, 255))
    ell(d, (88, 53, 93, 58), fill=(40, 20, 16, 255))


def build_tiao(rank):
    im = tile_base()
    d = ImageDraw.Draw(im)
    if rank == 1:
        bird_1tiao(d)
        return im
    if rank == 8:
        # 川麻画法：上 W（两端竖竹节，中间一个朝上的尖）、下 M（两端竖竹节，中间一个朝下的尖）
        # 参考「蜀乐四川麻将」八条：每个图形是「竖竹节 + 单个 ∧ / ∨」，
        # 不是两个峰；上 W 的连笔接在两侧竹节的下端，下 M 的连笔接在上端。
        # 拉高 + 收紧间隔：上段 28..110，下段 126..208，中间只留约 16
        for cy, pts in ((69, [(44, 106), (90, 32), (136, 106)]),
                        (167, [(44, 130), (90, 204), (136, 130)])):
            bamboo(d, 44, cy, 21, 82)
            bamboo(d, 136, cy, 21, 82)
            zigzag(d, pts, outline_w=17.5, mid_w=11.0, core_w=4.8)
        return im

    layouts = {
        2: ([(90, 78), (90, 160)], 30, 62, {}),
        3: ([(90, 62), (58, 152), (122, 152)], 26, 50, {}),
        4: ([(58, 72), (122, 72), (58, 158), (122, 158)], 26, 46, {}),
        5: ([(58, 64), (122, 64), (90, 114), (58, 164), (122, 164)], 24, 42, {2: True}),
        6: ([(52, 80), (90, 80), (128, 80), (52, 160), (90, 160), (128, 160)], 24, 56, {}),
        7: ([(90, 46), (52, 112), (90, 112), (128, 112), (52, 174), (90, 174), (128, 174)],
            22, 42, {0: True}),
        9: ([(50, 58), (90, 58), (130, 58), (50, 118), (90, 118), (130, 118),
             (50, 178), (90, 178), (130, 178)], 22, 38, {1: True, 4: True, 7: True}),
    }
    pos, w, h, reds = layouts[rank]
    for i, (x, y) in enumerate(pos):
        bamboo(d, x, y, w, h, red=(i in reds))
    return im


# ---------------------------------------------------------------- 万子
# 万字牌的数字：柔和白芯 + 深棕描边（与条子「白芯描边」同一套笔意），小尺寸下也清晰
WAN_NUM_FILL = (253, 249, 236, 255)
WAN_NUM_STROKE = (48, 32, 18, 255)


def build_wan(rank):
    im = tile_base()
    d = ImageDraw.Draw(im)
    cn = '一二三四五六七八九'[rank - 1]
    centered(d, (90, 76), cn, font(96), WAN_NUM_FILL,
             stroke=3.0, stroke_fill=WAN_NUM_STROKE)
    centered(d, (90, 168), '萬', font(84), RED)
    return im


# ---------------------------------------------------------------- 贴图 / 牌背 / 图标
def build_sheet():
    sheet = Image.new('RGBA', (CW * 9, CH * 3), (0, 0, 0, 0))
    for suit in range(3):
        for i in range(9):
            rank = i + 1
            if suit == 0:
                im = build_tiao(rank)
            elif suit == 1:
                im = build_tong(rank)
            else:
                im = build_wan(rank)
            im = im.resize((CW, CH), Image.LANCZOS)
            sheet.alpha_composite(im, (i * CW, suit * CH))
    path = os.path.join(OUT_DRAW, 'tiles.png')
    sheet.save(path)
    return path


def build_back():
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rr(d, (4, 4, CW - 5, CH - 5), 24, fill=(15, 72, 50, 255),
       outline=(212, 178, 101, 255), width=7)
    rr(d, (14, 14, CW - 15, CH - 15), 16, outline=(212, 178, 101, 170), width=2)
    step = 28
    for i in range(-CH, CW + CH, step):
        line(d, [(i, 0), (i + CH, CH)], (232, 196, 119, 28), 1.4)
        line(d, [(i, 0), (i - CH, CH)], (232, 196, 119, 28), 1.4)
    ell(d, (49, 74, 131, 166), fill=(20, 92, 64, 255), outline=GOLD, width=4)
    f = ImageFont.truetype(FONT_PATH, S(58), index=FONT_INDEX)
    centered(d, (90, 120), '麻', f, (238, 204, 128, 255))
    mask = Image.new('L', (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([S(4), S(4), S(CW - 5), S(CH - 5)],
                                           radius=S(24), fill=255)
    out = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out.resize((CW, CH), Image.LANCZOS)


def build_icon(size):
    k = 4
    n = size * k
    im = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([4 * k, 4 * k, n - 5 * k, n - 5 * k], radius=n // 6,
                        fill=(18, 86, 58, 255), outline=(232, 196, 119, 255),
                        width=max(3 * k, n // 24))
    tw, th = n * 0.60, n * 0.78
    x0, y0 = (n - tw) / 2, (n - th) / 2
    grad = Image.new('RGBA', (int(tw), int(th)), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(int(th)):
        t = y / max(1, int(th) - 1)
        gd.line([(0, y), (int(tw), y)],
                fill=(int(254 - 10 * t), int(252 - 18 * t), int(243 - 36 * t), 255))
    mask = Image.new('L', (int(tw), int(th)), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, int(tw) - 1, int(th) - 1],
                                           radius=int(n * 0.08), fill=255)
    im.paste(grad, (int(x0), int(y0)), mask)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([x0, y0, x0 + tw - 1, y0 + th - 1], radius=int(n * 0.1),
                        outline=(120, 92, 44, 255), width=max(2 * k, n // 40))
    f1 = ImageFont.truetype(FONT_PATH, int(n * 0.36), index=FONT_INDEX)
    bb = d.textbbox((0, 0), '發', font=f1)
    d.text((n / 2 - (bb[2] - bb[0]) / 2 - bb[0], n * 0.42 - (bb[3] - bb[1]) / 2 - bb[1]),
           '發', font=f1, fill=GREEN)
    f2 = ImageFont.truetype(FONT_PATH, int(n * 0.19), index=FONT_INDEX)
    bb = d.textbbox((0, 0), '血戰', font=f2)
    d.text((n / 2 - (bb[2] - bb[0]) / 2 - bb[0], n * 0.66 - (bb[3] - bb[1]) / 2 - bb[1]),
           '血戰', font=f2, fill=RED)
    return im.resize((size, size), Image.LANCZOS)


def main():
    os.makedirs(OUT_DRAW, exist_ok=True)
    # 牌面/牌背已改用 mjpilot-tiles-v1 素材包；默认只生成图标，避免覆盖 tiles.png / tile_back.png。
    # 如需重新生成旧版自绘牌面，可手动调用 build_sheet() 与 build_back()。
    sizes = {'mdpi': 48, 'hdpi': 72, 'xhdpi': 96, 'xxhdpi': 144, 'xxxhdpi': 192}
    for name, sz in sizes.items():
        os.makedirs(os.path.join(ROOT, 'app/src/main/res', f'mipmap-{name}'), exist_ok=True)
        build_icon(sz).save(os.path.join(ROOT, 'app/src/main/res', f'mipmap-{name}', 'ic_launcher.png'))
    print('icons ok')


if __name__ == '__main__':
    main()
