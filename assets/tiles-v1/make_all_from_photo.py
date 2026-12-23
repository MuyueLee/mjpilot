#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
实拍麻将牌 -> 可替换牌面素材（27 张：条 / 筒 / 万）
- 用双线性网格对齐 3x9 牌阵，逐张透视校正到 540x720
- 墨线、红字二值化后矢量化（Chaikin 平滑 + 8 倍画布多边形填充）
- 牌底、圆角、边框、透明区程序重绘，27 张完全一致
条：镂空槽填浅青（还原釉色缝）；筒/万：孔洞挖回透明（露出牌底）
"""
import os, cv2, numpy as np, json
from PIL import Image, ImageDraw

SRC = '/home/user/.doubao/agent_mode/workspace/.sessions/38460832857725698/attachments/企业微信截图_17980126337961.png'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mjpilot-tiles-v1")
IND = os.path.join(OUT, "individual")
os.makedirs(IND, exist_ok=True)

W_F, H_F = 180, 240
R = 8
W, H = W_F * R, H_F * R
PW, PH = 540, 720

PAPER_TOP = np.array([255, 253, 243], np.float32)
PAPER_BOT = np.array([237, 228, 206], np.float32)
EDGE_COL = (201, 185, 145)
RADIUS = 18 * R

INK = (18, 22, 21)
RED = (142, 38, 46)
CYAN = (191, 216, 205)
F = W / PW

# 照片中的行：0=万(上) 1=筒(中) 2=条(下)；成品牌序：row1=条 row2=筒 row3=万
SUITS = [("wan", 0), ("tong", 1), ("tiao", 2)]


def detect_grid(img):
    """用每行高亮牌面连通块拟合列心直线，得到 27 个对齐格子（尺寸取行中位数，保证等比一致）。"""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    V, S = hsv[..., 2], hsv[..., 1]
    bands = [(15, 180), (178, 342), (340, 506)]
    rough_x0, rough_pitch = 77.0, 121.6

    rows = []
    for (y0, y1) in bands:
        best = None
        for thr in (180, 175, 170, 165, 160):
            m = ((V[y0:y1] > thr) & (S[y0:y1] < 90)).astype(np.uint8) * 255
            m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
            n, lab, st, _ = cv2.connectedComponentsWithStats(m)
            comps = []
            for k in range(1, n):
                x, y, w, h, area = st[k]
                if area > 7000 and 100 <= w <= 140 and 135 <= h <= 178:
                    comps.append((x + w / 2, y0 + y + h / 2, w, h))
            if best is None or len(comps) > len(best):
                best = comps
            if len(comps) >= 8:
                break
        rows.append(best)

    def fit(comps):
        idx = [int(round((c[0] - rough_x0) / rough_pitch)) for c in comps]
        idx = [min(8, max(0, i)) for i in idx]
        xs = np.array([c[0] for c in comps], float)
        ii = np.array(idx, float)
        k, b0 = np.polyfit(ii, xs, 1)
        return k, b0

    # 27 张牌物理尺寸相同，统一裁剪框，保证成品大小完全一致（3:4）
    CW_, CH_ = 120.0, 160.0
    cells, geo = {}, []
    for r_, comps in enumerate(rows):
        k, b0 = fit(comps)
        w_med = float(np.median([c[2] for c in comps]))
        h_med = float(np.median([c[3] for c in comps]))
        y_med = float(np.median([c[1] for c in comps]))
        geo.append((k, b0, w_med, h_med, y_med, len(comps)))
        cells[r_] = []
        for i in range(9):
            cx = b0 + k * i
            cells[r_].append(np.array([
                [cx - CW_ / 2, y_med - CH_ / 2],
                [cx + CW_ / 2, y_med - CH_ / 2],
                [cx + CW_ / 2, y_med + CH_ / 2],
                [cx - CW_ / 2, y_med + CH_ / 2]], np.float32))
    for g in geo:
        print("row fit: pitch=%.2f x0=%.1f w=%.1f h=%.1f y=%.1f n=%d" % g)
    return cells


def face_shift(img_bgr, quad):
    """warp 后测牌面亮区中心偏移，返回需要平移的源像素 (dx,dy)。"""
    w = warp_tile(img_bgr, quad)
    hsv = cv2.cvtColor(w, cv2.COLOR_BGR2HSV)
    m = ((hsv[..., 2] > 150) & (hsv[..., 1] < 110)).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    cand = [k for k in range(1, n) if st[k, 4] > 20000]
    if not cand:
        return 0.0, 0.0
    k = max(cand, key=lambda t: st[t, 4])
    x, y, ww, hh, _ = st[k]
    dx_w = (x + ww / 2) - PW / 2
    dy_w = (y + hh / 2) - PH / 2
    # warp 后 1px ≈ 源图 (格宽/PW) px
    return -dx_w * (abs(quad[1][0] - quad[0][0]) / PW), -dy_w * (abs(quad[2][1] - quad[1][1]) / PH)


def warp_tile(img, quad):
    dst = np.array([[0, 0], [PW, 0], [PW, PH], [0, PH]], np.float32)
    return cv2.warpPerspective(img, cv2.getPerspectiveTransform(quad, dst), (PW, PH), flags=cv2.INTER_CUBIC)


def normalize(img_bgr):
    rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB).astype(np.float32)
    L = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    bright = np.where(L > np.percentile(L, 55), L, 0).astype(np.float32)
    P = cv2.dilate(bright, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (45, 45)))
    P = np.where(P < 60, np.percentile(L, 75), P)
    P = cv2.GaussianBlur(P, (0, 0), 24)
    paper = np.array([243, 236, 219], np.float32)
    return np.clip(rgb * (paper / (P[..., None] + 1e-3)), 0, 255)


def masks_from(rgb, ink_thr=0.45, red_thr=0.32, red_redness=28, red_lmax=175):
    L = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    redness = rgb[..., 0] - (rgb[..., 1] + rgb[..., 2]) / 2
    alpha = np.clip((236.0 - L) / (236.0 - 40.0), 0, 1)
    ink = ((alpha > ink_thr) & (redness < 26)).astype(np.uint8) * 255
    red = ((alpha > red_thr) & (redness >= red_redness) & (L < red_lmax)).astype(np.uint8) * 255
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    red = cv2.morphologyEx(red, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    return ink, cv2.subtract(red, ink)


def holes_of(mask):
    inv = 255 - mask
    ff = inv.copy()
    cv2.floodFill(ff, np.zeros((PH + 2, PW + 2), np.uint8), (0, 0), 128)
    return ((ff == 255) & (inv == 255)).astype(np.uint8) * 255


def smooth_closed(poly, iters=2):
    p = np.asarray(poly, np.float32)
    for _ in range(iters):
        q = []
        for i in range(len(p)):
            a, b = p[i], p[(i + 1) % len(p)]
            q.append(0.75 * a + 0.25 * b)
            q.append(0.25 * a + 0.75 * b)
        p = np.array(q, np.float32)
    return p


def layers(mask, eps=1.4, min_area=80):
    """按层级返回 [(depth, polygon)]，用于偶奇填充（外实、孔挖、孔中再实…）"""
    cnts, hier = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    if hier is None:
        return []
    hier = hier[0]
    out = []
    for i, c in enumerate(cnts):
        if cv2.contourArea(c) < min_area:
            continue
        ap = cv2.approxPolyDP(c, eps, True).reshape(-1, 2)
        if len(ap) < 3:
            continue
        d, j = 0, hier[i][3]
        while j != -1:
            d += 1
            j = hier[j][3]
        out.append((d, smooth_closed(ap, 2)))
    out.sort(key=lambda t: t[0])
    return out


def face_plate():
    r = RADIUS
    box = (1 * R, 1 * R, W - 1 * R, H - 1 * R)
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).rounded_rectangle(box, radius=r, fill=255)
    g = np.linspace(0, 1, H)[:, None, None]
    arr = PAPER_TOP[None, None, :] * (1 - g) + PAPER_BOT[None, None, :] * g
    arr = np.repeat(arr, W, axis=1)
    arr = np.clip(arr + np.random.default_rng(9).normal(0, 1.4, (H, W, 1)), 0, 255).astype(np.uint8)
    sheet = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sheet.paste(Image.fromarray(arr).convert("RGBA"), (0, 0), m)
    d = ImageDraw.Draw(sheet)
    d.rounded_rectangle(box, radius=r, outline=EDGE_COL + (255,), width=int(1.6 * R))
    d.rounded_rectangle((box[0] + 7 * R, box[1] + 7 * R, box[2] - 7 * R, box[3] - 7 * R),
                        radius=int(r - 6 * R), outline=(255, 249, 234, 255), width=int(0.9 * R))
    return sheet, m


def fill_layer(layer, mask, color, eps=1.4, min_area=80):
    """偶奇规则填充：depth 偶数上色，奇数挖透明"""
    d = ImageDraw.Draw(layer)
    for depth, p in layers(mask, eps, min_area):
        pts = [(float(x * F), float(y * F)) for x, y in p]
        d.polygon(pts, fill=(color + (255,)) if depth % 2 == 0 else (0, 0, 0, 0))


def masks_of(warped, suit):
    rgb = normalize(warped)
    ink_thr = 0.42 if suit == "wan" else 0.45
    if suit == "wan":
        ink, red = masks_from(rgb, ink_thr=ink_thr, red_thr=0.28)
    elif suit == "tong":
        # 筒子的红色小圆是「红环+浅粉环+红心」，阈值放宽会把浅粉环吃掉，导致内外圈粘连
        ink, red = masks_from(rgb, ink_thr=ink_thr, red_thr=0.46, red_redness=36, red_lmax=150)
    else:
        ink, red = masks_from(rgb, ink_thr=ink_thr, red_thr=0.32)

    # 先剥掉「牌外背景」：与四角同色且与画布边连通的暗区（桌布/缝隙），否则会被当成墨线，
    # 在牌缘内侧留一条黑边
    bgr = warped.astype(np.float32)
    corners = np.concatenate([bgr[:3, :3].reshape(-1, 3), bgr[:3, -3:].reshape(-1, 3),
                              bgr[-3:, :3].reshape(-1, 3), bgr[-3:, -3:].reshape(-1, 3)])
    med = np.median(corners, axis=0)
    cand = (np.linalg.norm(bgr - med, axis=2) < 60).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(cand)
    bgm = np.zeros((PH, PW), np.uint8)
    for k in range(1, n):
        x, y, w, h, area = st[k]
        if area < 400:
            continue
        if x <= 1 or y <= 1 or x + w >= PW - 1 or y + h >= PH - 1:
            bgm[lab == k] = 255
    ink[bgm > 0] = 0
    red[bgm > 0] = 0

    # 只裁掉牌边斜面与邻牌反光：圆角矩形面罩（万字行顶部放宽，避免切掉「七/八/九」的顶笔）
    top_in = 10 if suit == "wan" else 22
    box = (22, top_in, PW - 22, PH - 22)
    m_img = Image.new("L", (PW, PH), 0)
    ImageDraw.Draw(m_img).rounded_rectangle(box, radius=26, fill=255)
    fm = np.array(m_img)
    # 四角小方块再清一遍：牌缘圆弧处的暗影（曾表现为一条细黑纹）
    for cx, cy in ((0, 0), (PW - 64, 0), (0, PH - 64), (PW - 64, PH - 64)):
        fm[cy:cy + 64, cx:cx + 64] = 0
    ink = cv2.bitwise_and(ink, fm)
    red = cv2.bitwise_and(red, fm)

    def strip_border(mask, margin=22):
        """只去掉贴着牌边的「细长」串色/反光；正常字形与图案（粗笔画）保留"""
        n_, lab_, st_, _ = cv2.connectedComponentsWithStats(mask)
        out = np.zeros_like(mask)
        for k in range(1, n_):
            x, y, w, h, area = st_[k]
            touch = (x < margin or y < margin or x + w > PW - margin or y + h > PH - margin)
            thin = (min(w, h) < 16) or area < 800
            if touch and thin:
                continue
            out[lab_ == k] = 255
        return out

    def drop_wisps(mask, margin=30, max_area=420):
        """清掉贴边的小碎块（牌缘反光的残余，如一条左下那条 2px 细纹）"""
        n_, lab_, st_, _ = cv2.connectedComponentsWithStats(mask)
        out = mask.copy()
        for k in range(1, n_):
            x, y, w, h, area = st_[k]
            near = (x < margin or y < margin or x + w > PW - margin or y + h > PH - margin)
            if near and area <= max_area:
                out[lab_ == k] = 0
        return out

    return drop_wisps(strip_border(ink)), drop_wisps(strip_border(red))


def shift_mask(mask, dx, dy):
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(mask, M, (PW, PH), flags=cv2.INTER_NEAREST, borderValue=0)


def bbox_of(mask):
    ys, xs = np.where(mask > 0)
    return xs.min(), ys.min(), xs.max(), ys.max()


def build_tile(warped, suit, ink=None, red=None):
    if ink is None or red is None:
        ink, red = masks_of(warped, suit)

    # 掩膜 -> 抗锯齿 alpha（比多边形近似更忠实原形：细环不会被简化成方角，也不会因 min_area 丢孔）
    def alpha_of(mask, sigma=1.0):
        a = cv2.GaussianBlur(mask.astype(np.float32) / 255.0, (0, 0), sigma)
        return Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8)).resize((W, H), Image.LANCZOS)

    def color_layer(mask, color, sigma=1.0):
        lay = Image.new("RGBA", (W, H), color + (0,))
        lay.putalpha(alpha_of(mask, sigma))
        return lay

    art = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    if suit == "tiao":
        # 条子：先在底层铺一层浅青（镂空槽/鸟身内部），再把墨与红压上去
        holes = np.zeros((PH, PW), np.uint8)
        for mask in (ink, red):
            holes = np.maximum(holes, cv2.dilate(holes_of(mask), np.ones((3, 3), np.uint8)))
        art.alpha_composite(color_layer(holes, CYAN, 1.2))

    art.alpha_composite(color_layer(ink, INK, 1.0))
    art.alpha_composite(color_layer(red, RED, 1.0))

    face, rmask = face_plate()
    face.alpha_composite(art)
    arr = np.array(face)
    arr[..., 3] = np.minimum(arr[..., 3], np.array(rmask))
    return Image.fromarray(arr, "RGBA").resize((W_F, H_F), Image.LANCZOS)


def main():
    img = cv2.imread(SRC)
    cells = detect_grid(img)
    # 万字统一模板：用一万的「萬」字做母版，其余万字牌只取自己的顶部数字
    wan_warps = [warp_tile(img, cells[0][i]) for i in range(9)]
    wan_masks = [masks_of(w, "wan") for w in wan_warps]
    m_ink0, m_red0 = wan_masks[0]
    # 母版只保留「萬」本体（去掉贴边的零星串色）
    n_, lab_, st_, _ = cv2.connectedComponentsWithStats(m_red0)
    keep = np.zeros_like(m_red0)
    for k in range(1, n_):
        if st_[k, 4] >= 3000:
            keep[lab_ == k] = 255
    m_red0 = keep
    # 「萬」母版笔画收细一档（腐蚀 2px@540 ≈ 0.67px@180）
    m_red0 = cv2.erode(m_red0, np.ones((3, 3), np.uint8), iterations=2)
    m_red0 = cv2.dilate(m_red0, np.ones((3, 3), np.uint8), iterations=1)   # 轻微回补，保持笔画不塌
    bx0, by0, bx1, by1 = bbox_of(m_red0)

    def numeral_of(ink_i, red_i):
        """顶部数字：把本张「萬」的深色边缘从墨层里剔掉（红字的暗边会被判成墨），再清零星噪点"""
        n_, lab_, st_, _ = cv2.connectedComponentsWithStats(red_i)
        cand = [k for k in range(1, n_) if st_[k, 4] >= 3000]
        glyph = np.zeros_like(red_i)
        if cand:
            k_big = max(cand, key=lambda k: st_[k, 4])
            glyph[lab_ == k_big] = 255
        glyph = cv2.dilate(glyph, np.ones((17, 17), np.uint8))
        m2 = cv2.bitwise_and(ink_i, cv2.bitwise_not(glyph))
        n2, lab2, st2, _ = cv2.connectedComponentsWithStats(m2)
        out = np.zeros_like(m2)
        for k in range(1, n2):
            if st2[k, 4] >= 700 and st2[k, 1] < PH / 2:   # 数字只在上半张，排除底部贴边阴影
                out[lab2 == k] = 255
        return out
    top_ref = bbox_of(m_ink0)[1]          # 一万顶部的留白基准
    bot_ref = by1 - PH                      # 萬字底边到牌底的距离基准（负数）
    cx_ref = (bx0 + bx1) / 2                 # 萬字水平中心
    master_red = m_red0
    wan_fix = []
    for i in range(9):
        ink_i, red_i = wan_masks[i]
        ink_i = numeral_of(ink_i, red_i)
        if i == 0:
            wan_fix.append((ink_i, master_red))
            continue
        ix0, iy0, ix1, iy1 = bbox_of(ink_i)
        dx = int(round(cx_ref - (ix0 + ix1) / 2))
        dy = int(round(top_ref - iy0))
        wan_fix.append((shift_mask(ink_i, dx, dy), master_red))

    rows = {}
    for suit, prow in SUITS:
        tiles = []
        for i in range(9):
            warped = warp_tile(img, cells[prow][i])
            if suit == "wan":
                t = build_tile(warped, suit, ink=wan_fix[i][0], red=wan_fix[i][1])
            else:
                t = build_tile(warped, suit)
            tiles.append(t)
            t.save(os.path.join(IND, f"tile_0{i+1}_{suit}.png"))
        rows[suit] = tiles

    # 条带
    for suit in ("tiao", "tong", "wan"):
        strip = Image.new("RGBA", (W_F * 9, H_F), (0, 0, 0, 0))
        for i, t in enumerate(rows[suit]):
            strip.paste(t, (i * W_F, 0))
        strip.save(os.path.join(OUT, f"tiles_row_{suit}_1620x240.png"))

    # 图集：行1 条 / 行2 筒 / 行3 万
    atlas = Image.new("RGBA", (1620, 720), (0, 0, 0, 0))
    for r_, suit in enumerate(("tiao", "tong", "wan")):
        for i, t in enumerate(rows[suit]):
            atlas.alpha_composite(t, (i * W_F, r_ * H_F))
    atlas.save(os.path.join(OUT, "tiles.png"))

    # 预览
    for suit in ("tiao", "tong", "wan"):
        pad = 26
        prev = Image.new("RGBA", (9 * W_F + 10 * pad, H_F + 2 * pad), (10, 92, 60, 255))
        for i, t in enumerate(rows[suit]):
            prev.alpha_composite(t, (pad + i * (W_F + pad), pad))
        prev.save(os.path.join(OUT, f"preview_{suit}.png"))

    # 整副预览（3 行）
    pad = 26
    prev = Image.new("RGBA", (1620 + 2 * pad, 720 + 3 * pad), (10, 92, 60, 255))
    prev.alpha_composite(atlas, (pad, pad))
    prev.save(os.path.join(OUT, "preview_all.png"))

    # 小尺寸可读性
    small = Image.new("RGBA", (9 * 49 + 10 * 12, 3 * 65 + 2 * 12 + 12), (10, 92, 60, 255))
    for r_, suit in enumerate(("tiao", "tong", "wan")):
        for i, t in enumerate(rows[suit]):
            small.alpha_composite(t.resize((49, 65), Image.LANCZOS), (12 + i * (49 + 12), 12 + r_ * (65 + 12)))
    small.save(os.path.join(OUT, "check_49x65.png"))

    print("done")


if __name__ == "__main__":
    main()
