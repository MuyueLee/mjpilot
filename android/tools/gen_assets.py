#!/usr/bin/env python3
"""生成牌面贴图与启动图标（全部为自绘素材，参考传统麻将牌面造型）。

用法：python3 tools/gen_assets.py [字体路径]
默认使用 Noto Serif CJK SC（Bold）；也可指定任意含中文字形的 TTC/TTF/OTF。
"""
import os
import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DRAW = os.path.join(ROOT, 'app/src/main/res/drawable-nodpi')
FONT_PATH = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc'
FONT_INDEX = 2
CW, CH = 180, 240

INK = (34, 52, 84, 255)
RED = (176, 42, 36, 255)
GREEN = (28, 122, 68, 255)
GREEN_D = (12, 74, 40, 255)
BLUE = (30, 92, 158, 255)
BLUE_D = (18, 58, 104, 255)
GOLD = (214, 178, 106, 255)


def font(size):
    return ImageFont.truetype(FONT_PATH, size, index=FONT_INDEX)


def tile_base(shadow=True):
    im = Image.new('RGBA', (CW + 16, CH + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    ox, oy = 8, 4
    if shadow:
        sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
        ds = ImageDraw.Draw(sh)
        ds.rounded_rectangle([ox + 2, oy + 7, ox + CW - 2, oy + CH + 3], radius=24,
                             fill=(0, 0, 0, 110))
        sh = sh.filter(ImageFilter.GaussianBlur(5))
        im = Image.alpha_composite(im, sh)
        d = ImageDraw.Draw(im)
    # 垂直渐变：象牙白 -> 暖米色
    grad = Image.new('RGBA', (CW, CH), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(CH):
        t = y / (CH - 1)
        r = int(255 - (255 - 235) * t)
        g = int(254 - (254 - 219) * t)
        b = int(244 - (244 - 184) * t)
        gd.line([(0, y), (CW, y)], fill=(r, g, b, 255))
    mask = Image.new('L', (CW, CH), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, CW - 1, CH - 1], radius=24, fill=255)
    im.paste(grad, (ox, oy), mask)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([ox, oy, ox + CW - 1, oy + CH - 1], radius=24,
                        outline=(150, 112, 54, 255), width=7)
    d.rounded_rectangle([ox + 9, oy + 9, ox + CW - 10, oy + CH - 10], radius=17,
                        outline=(255, 250, 232, 190), width=2)
    # 顶部高光 & 底部暗角
    d.rounded_rectangle([ox + 18, oy + 14, ox + CW - 19, oy + 34], radius=10,
                        fill=(255, 255, 255, 60))
    return im, ox, oy


def centered(d, xy, text, fnt, fill, stroke=0, stroke_fill=None):
    x, y = xy
    bb = d.textbbox((0, 0), text, font=fnt, stroke_width=stroke)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text((x - tw / 2 - bb[0], y - th / 2 - bb[1]), text, font=fnt, fill=fill,
           stroke_width=stroke, stroke_fill=stroke_fill)


def small_num(d, ox, oy, n, color):
    f = font(28)
    fill = tuple(color[:3]) + (150,)
    d.text((ox + 12, oy + 8), str(n), font=f, fill=fill)


def pip(d, cx, cy, r, base, dark):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=dark, outline=dark)
    d.ellipse([cx - r + 4, cy - r + 4, cx + r - 4, cy + r - 4], fill=base)
    d.ellipse([cx - r * 0.52, cy - r * 0.52, cx + r * 0.52, cy + r * 0.52],
              fill=(245, 250, 255, 255))
    d.ellipse([cx - r * 0.24, cy - r * 0.24, cx + r * 0.24, cy + r * 0.24], fill=base)


def stick(d, cx, cy, w, h):
    # 竹节：绿色主体 + 深色描边 + 白色高光 + 红色竹节
    d.rounded_rectangle([cx - w / 2 - 2, cy - h / 2 - 2, cx + w / 2 + 2, cy + h / 2 + 2],
                        radius=w // 2, fill=GREEN_D)
    d.rounded_rectangle([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2],
                        radius=max(3, w // 2), fill=GREEN)
    d.rectangle([cx - w / 2 + 2, cy - h / 2 + 6, cx - w / 2 + 5, cy + h / 2 - 6],
                fill=(228, 246, 224, 190))
    for frac in (-0.32, 0.32):
        y = cy + frac * h
        d.rectangle([cx - w / 2 - 1, y - 3, cx + w / 2 + 1, y + 3], fill=RED)


def pattern_positions(n):
    if n == 1:
        return [(90, 128)]
    if n == 2:
        return [(90, 66), (90, 182)]
    if n == 3:
        return [(54, 62), (90, 132), (126, 202)]
    if n == 4:
        return [(54, 70), (126, 70), (54, 190), (126, 190)]
    if n == 5:
        return [(54, 68), (126, 68), (90, 130), (54, 192), (126, 192)]
    if n == 6:
        return [(54, 64), (126, 64), (54, 132), (126, 132), (54, 200), (126, 200)]
    if n == 7:
        return [(50, 58), (90, 58), (130, 58), (60, 122), (120, 122),
                (60, 188), (120, 188)]
    if n == 8:
        return [(52, 56), (128, 56), (52, 104), (128, 104),
                (52, 156), (128, 156), (52, 206), (128, 206)]
    return [(50, 58), (90, 58), (130, 58), (50, 132), (90, 132), (130, 132),
            (50, 204), (90, 204), (130, 204)]


def build_tong(rank, ox, oy):
    im, ox, oy = tile_base()
    d = ImageDraw.Draw(im)
    small_num(d, ox, oy, rank, BLUE_D[:3])
    pos = pattern_positions(rank)
    r = 25 if rank <= 6 else 21
    if rank == 1:
        r = 46
        cx, cy = ox + 90, oy + 132
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BLUE_D)
        d.ellipse([cx - r + 6, cy - r + 6, cx + r - 6, cy + r - 6], fill=BLUE)
        d.ellipse([cx - r * 0.55, cy - r * 0.55, cx + r * 0.55, cy + r * 0.55],
                  fill=(242, 248, 255, 255))
        d.ellipse([cx - r * 0.26, cy - r * 0.26, cx + r * 0.26, cy + r * 0.26], fill=BLUE)
    elif rank == 2:
        r = 34
        for (x, y) in pos:
            pip(d, ox + x, oy + y, r, BLUE, BLUE_D)
    else:
        for (x, y) in pos:
            pip(d, ox + x, oy + y, r, BLUE, BLUE_D)
    return im


def build_tiao(rank, ox, oy):
    im, ox, oy = tile_base()
    d = ImageDraw.Draw(im)
    small_num(d, ox, oy, rank, GREEN_D[:3])
    if rank == 1:
        # 幺鸡：一竿大竹，两片叶子
        cx, cy = ox + 90, oy + 126
        stick(d, cx, cy, 30, 150)
        for sgn in (-1, 1):
            pts = [(cx, cy - 70), (cx + sgn * 46, cy - 100), (cx + sgn * 30, cy - 60)]
            d.polygon(pts, fill=GREEN)
            d.line(pts + [pts[0]], fill=GREEN_D, width=3)
    else:
        pos = pattern_positions(rank)
        h = {2: 104, 3: 76, 4: 72, 5: 64, 6: 56, 7: 52, 8: 42, 9: 42}.get(rank, 44)
        w = 14 if rank <= 5 else 11
        for (x, y) in pos:
            stick(d, ox + x, oy + y, w, h)
    return im


def build_wan(rank, ox, oy):
    im, ox, oy = tile_base()
    d = ImageDraw.Draw(im)
    cn = '一二三四五六七八九'[rank - 1]
    centered(d, (ox + 90, oy + 74), cn, font(36 + 62), INK)
    centered(d, (ox + 90, oy + 166), '萬', font(86), RED)
    return im


def build_sheet():
    sheet = Image.new('RGBA', (CW * 9, CH * 3), (0, 0, 0, 0))
    for suit in range(3):
        for i in range(9):
            rank = i + 1
            if suit == 0:
                im = build_tiao(rank, 0, 0)
            elif suit == 1:
                im = build_tong(rank, 0, 0)
            else:
                im = build_wan(rank, 0, 0)
            # 去掉每张图自带的 8px 偏移，裁到 180x240
            sheet.alpha_composite(im.crop((8, 4, 8 + CW, 4 + CH)), (i * CW, suit * CH))
    path = os.path.join(OUT_DRAW, 'tiles.png')
    sheet.save(path)
    return path


def build_back():
    im = Image.new('RGBA', (CW, CH), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = 24
    d.rounded_rectangle([4, 4, CW - 5, CH - 5], radius=r, fill=(15, 72, 50, 255),
                        outline=(212, 178, 101, 255), width=7)
    d.rounded_rectangle([14, 14, CW - 15, CH - 15], radius=16,
                        outline=(212, 178, 101, 170), width=2)
    # 菱形纹
    step = 28
    for i in range(-CH, CW + CH, step):
        d.line([(i, 0), (i + CH, CH)], fill=(232, 196, 119, 28), width=2)
        d.line([(i, 0), (i - CH, CH)], fill=(232, 196, 119, 28), width=2)
    # 中央徽记
    d.ellipse([49, 74, 131, 166], fill=(20, 92, 64, 255), outline=GOLD, width=4)
    centered(d, (90, 120), '麻', font(58), (238, 204, 128, 255))
    mask = Image.new('L', (CW, CH), 0)
    ImageDraw.Draw(mask).rounded_rectangle([4, 4, CW - 5, CH - 5], radius=r, fill=255)
    out = Image.new('RGBA', (CW, CH), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def build_icon(size):
    im = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([4, 4, size - 5, size - 5], radius=size // 6,
                        fill=(18, 86, 58, 255), outline=(232, 196, 119, 255),
                        width=max(3, size // 24))
    # 一张牌
    m = size * 0.16
    tw, th = size * 0.60, size * 0.78
    x0, y0 = (size - tw) / 2, (size - th) / 2
    grad = Image.new('RGBA', (int(tw), int(th)), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(int(th)):
        t = y / max(1, int(th) - 1)
        gd.line([(0, y), (int(tw), y)],
                fill=(int(255 - 20 * t), int(254 - 35 * t), int(244 - 60 * t), 255))
    mask = Image.new('L', (int(tw), int(th)), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, int(tw) - 1, int(th) - 1],
                                           radius=int(size * 0.08), fill=255)
    im.paste(grad, (int(x0), int(y0)), mask)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([x0, y0, x0 + tw - 1, y0 + th - 1], radius=int(size * 0.1),
                        outline=(150, 112, 54, 255), width=max(2, size // 40))
    f1 = font(int(size * 0.36))
    centered(d, (size / 2, size * 0.42), '發', f1, GREEN)
    f2 = font(int(size * 0.19))
    centered(d, (size / 2, size * 0.66), '血戰', f2, RED)
    return im


def main():
    os.makedirs(OUT_DRAW, exist_ok=True)
    p = build_sheet()
    print('tiles:', p)
    build_back().save(os.path.join(OUT_DRAW, 'tile_back.png'))
    sizes = {'mdpi': 48, 'hdpi': 72, 'xhdpi': 96, 'xxhdpi': 144, 'xxxhdpi': 192}
    for name, sz in sizes.items():
        os.makedirs(os.path.join(ROOT, 'app/src/main/res', f'mipmap-{name}'), exist_ok=True)
        build_icon(sz).save(os.path.join(ROOT, 'app/src/main/res', f'mipmap-{name}', 'ic_launcher.png'))
    print('icons ok')


if __name__ == '__main__':
    main()
