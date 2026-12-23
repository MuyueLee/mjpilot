"""生成牌背 tile_back.png（180×240 RGBA）：深绿底 + 金色细纹，无文字、无方向性、圆角与牌面一致"""
import math
import numpy as np
from PIL import Image, ImageDraw

W, H = 180, 240
R = 8                     # 8 倍超采样
CW, CH = W * R, H * R
RADIUS = 18 * R
BOX = (1 * R, 1 * R, CW - 1 * R, CH - 1 * R)

GREEN_TOP = np.array([18, 84, 60], float)
GREEN_BOT = np.array([7, 52, 37], float)
GOLD = (208, 174, 112, 255)
GOLD_SOFT = (188, 152, 92, 255)
EDGE_COL = (150, 128, 88)


def canvas():
    ys = np.linspace(0, 1, CH)[:, None, None]
    ys = np.abs(ys - 0.42) / 0.58          # 上下对称的渐变，旋转后观感一致
    arr = GREEN_TOP[None, None, :] * (1 - ys) + GREEN_BOT[None, None, :] * ys
    arr = np.repeat(arr, CW, axis=1)
    # 细噪点，模拟压纹纸
    arr = np.clip(arr + np.random.default_rng(3).normal(0, 2.0, (CH, CW, 1)), 0, 255)
    return Image.fromarray(arr.astype(np.uint8)).convert("RGBA")


def pattern(img):
    d = ImageDraw.Draw(img)
    # 45° 斜纹网格：菱形阵，4 折对称
    step = 26 * R
    off = step / 2
    for k in range(-CH, CW + CH, step):
        d.line([(k, 0), (k + CH, CH)], fill=GOLD_SOFT, width=int(0.55 * R))
        d.line([(k, 0), (k - CH, CH)], fill=GOLD_SOFT, width=int(0.55 * R))
    # 网格交点小菱形
    for x in range(-CH, CW + CH, step):
        for y in range(0, CH, step):
            cx, cy = x + y + off * 0, y
        # 占位，实际交点由下方循环生成
    for x in range(-CH - step, CW + CH + step, step):
        for y in range(-step, CH + step, step):
            px, py = x + y, y
            if 0 <= px <= CW:
                r = 2.2 * R
                d.polygon([(px, py - r), (px + r, py), (px, py + r), (px - r, py)], fill=GOLD)
    # 内边框
    d.rounded_rectangle((13 * R, 13 * R, CW - 13 * R, CH - 13 * R),
                        radius=int(RADIUS * 0.62), outline=GOLD, width=int(1.5 * R))
    d.rounded_rectangle((17 * R, 17 * R, CW - 17 * R, CH - 17 * R),
                        radius=int(RADIUS * 0.56), outline=GOLD_SOFT, width=int(0.5 * R))


def center_motif(img):
    d = ImageDraw.Draw(img)
    cx, cy = CW / 2, CH / 2
    # 先盖一块底色的圆形徽章，避免斜纹穿过中心纹样
    rad = 52 * R
    disc = Image.new("RGBA", (int(2 * rad), int(2 * rad)), (0, 0, 0, 0))
    dd = ImageDraw.Draw(disc)
    dd.ellipse((0, 0, 2 * rad - 1, 2 * rad - 1), fill=(11, 62, 44, 255))
    img.paste(disc, (int(cx - rad), int(cy - rad)), disc)
    d = ImageDraw.Draw(img)
    d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), outline=GOLD, width=int(1.2 * R))
    # 四折对称花：中心圆 + 四向菱形瓣 + 外圈云纹角
    ring = 0
    for r_, w_ in ((34 * R, 1.6 * R), (25 * R, 0.8 * R)):
        d.ellipse((cx - r_, cy - r_, cx + r_, cy + r_), outline=GOLD, width=int(w_))
    petal_d = 12 * R
    for ang in (0, 90, 180, 270):
        a = math.radians(ang)
        px, py = cx + 24 * R * math.cos(a), cy + 24 * R * math.sin(a)
        d.polygon([(px, py - petal_d), (px + petal_d, py), (px, py + petal_d), (px - petal_d, py)],
                  outline=GOLD, width=int(1.1 * R))
    # 中心实心小菱形（旋转 90° 不变）
    r3 = 9 * R
    d.polygon([(cx, cy - r3), (cx + r3, cy), (cx, cy + r3), (cx - r3, cy)], fill=GOLD)
    # 四角对位小花（同样 4 折对称）
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        qx, qy = cx + sx * 46 * R, cy + sy * 62 * R
        rr = 7 * R
        d.polygon([(qx, qy - rr), (qx + rr, qy), (qx, qy + rr), (qx - rr, qy)], outline=GOLD_SOFT,
                  width=int(0.9 * R))


def main():
    img = canvas()
    pattern(img)
    center_motif(img)

    # 圆角遮罩 + 牌缘立体感（与牌面同参数）
    m = Image.new("L", (CW, CH), 0)
    ImageDraw.Draw(m).rounded_rectangle(BOX, radius=RADIUS, fill=255)
    out = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    out.paste(img, (0, 0), m)
    d = ImageDraw.Draw(out)
    d.rounded_rectangle(BOX, radius=RADIUS, outline=EDGE_COL + (255,), width=int(1.6 * R))
    d.rounded_rectangle((BOX[0] + 7 * R, BOX[1] + 7 * R, BOX[2] - 7 * R, BOX[3] - 7 * R),
                        radius=int(RADIUS - 6 * R), outline=(226, 205, 160, 255), width=int(0.9 * R))

    # 只保留圆角外的透明
    a = np.array(out.split()[-1])
    a = np.where(np.array(m) > 0, a, 0)
    out.putalpha(Image.fromarray(a))
    out = out.resize((W, H), Image.LANCZOS)
    out.save("mjpilot-tiles-v1/tile_back.png")
    out.save("mjpilot-tiles-v1/individual/tile_back.png")
    print("back ok", out.size, out.mode)


if __name__ == "__main__":
    main()
