# -*- coding: utf-8 -*-
"""骨架 -> TrueType 轮廓（自研渲染，几何黑体风格 v2）。

笔画格式（向后兼容 v1 纯折线）：
    [pts, wm]            纯折线、等宽
    [pts, wm, meta]      meta dict:
        curve: True      pts 为 [on,off,on,off,...] 二次贝塞尔控制点列
        w: (w0,w1)       笔宽倍率沿笔画线性渐变
        w: [w0..wn]      笔宽倍率按 on-curve 点逐点给定（段内插值）

渲染：
  * 直笔（2 点等宽）输出精确矩形，保证横平竖直。
  * 折线笔输出斜接(miter)带状轮廓，拐点不再补方形关节（消除方形毛刺）。
  * 曲线笔采样中心线后以 qCurveTo 平滑带状轮廓输出，关节自然圆转。
  * 灰度：按整字墨迹面积/包围盒面积计算密度替代"数笔画"减细。
设计空间 y 向下 -> 字体坐标 y 向上翻转。
"""
import math
from fontTools.pens.ttGlyphPen import TTGlyphPen

UPM = 1000
ASCENT = 880
DESCENT = -120
BASE_W = 86          # 基础笔宽（设计单位）；黑体需足够笔重，避免线框感

DENSITY0 = 0.80      # 目标墨迹密度上限，超过则按比例减细
FACTOR_MIN = 0.72    # 减细下限（保持笔重，不过度发虚）

# ---- 刻本体（仿古籍刻本笔意）常量 ----
H_SCALE = 0.62       # 横细
V_SCALE = 1.00       # 竖粗
D_SCALE = 0.82       # 撇捺斜笔
DING = 0.58          # 横画右端顿笔外凸比例
SEAL = 0.62          # 顿笔长度（相对笔宽）
CURVE_SAMPLES = 14   # 每二次段采样数


def _flip(p):
    return (p[0], ASCENT - p[1])


def _clockwise(pts):
    area = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        area += x0 * y1 - x1 * y0
    return pts if area < 0 else pts[::-1]


def _meta(st):
    return st[2] if len(st) > 2 and isinstance(st[2], dict) else {}


def _widths(meta, non):
    """每个 on-curve 点的笔宽倍率数组。"""
    prof = meta.get('w')
    if not prof:
        return [1.0] * non
    if len(prof) == non:
        return list(prof)
    if len(prof) == 2 and non >= 2:
        a, b = prof
        return [a + (b - a) * i / (non - 1) for i in range(non)]
    return [1.0] * non


def _centerline(st):
    """返回采样中心线 [(x, y, wmult), ...]（设计坐标，y 向下）。"""
    pts, wm = st[0], st[1]
    meta = _meta(st)
    curve = bool(meta.get('curve'))
    on = pts[0::2] if curve else pts
    W = _widths(meta, len(on))
    samples = []
    if curve:
        nseg = (len(pts) - 1) // 2
        for i in range(nseg):
            p0, c, p1 = pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
            w0, w1 = W[i], W[i + 1]
            for k in range(CURVE_SAMPLES + 1):
                if i > 0 and k == 0:
                    continue
                t = k / CURVE_SAMPLES
                u = 1 - t
                x = u * u * p0[0] + 2 * t * u * c[0] + t * t * p1[0]
                y = u * u * p0[1] + 2 * t * u * c[1] + t * t * p1[1]
                samples.append((x, y, w0 + (w1 - w0) * t))
    else:
        # 折线：宽度有渐变时按段细分，等宽时保留原始折点（斜接角）
        taper = any(abs(W[i] - W[i + 1]) > 1e-6 for i in range(len(W) - 1))
        for i in range(len(pts) - 1):
            p0, p1 = pts[i], pts[i + 1]
            w0, w1 = W[i], W[i + 1]
            n = max(2, int(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / 40)) if taper else 1
            for k in range(n + 1):
                if i > 0 and k == 0:
                    continue
                t = k / n
                samples.append((p0[0] + (p1[0] - p0[0]) * t,
                                p0[1] + (p1[1] - p0[1]) * t,
                                w0 + (w1 - w0) * t))
        if len(pts) == 1:
            samples = [(pts[0][0], pts[0][1], W[0])]
    return samples


def _density(samples, base_w):
    """墨迹面积/包围盒面积（忽略重叠，重叠多的字自然更密->更细）。"""
    if len(samples) < 2:
        return 0.0
    ink = 0.0
    xs = [s[0] for s in samples]
    ys = [s[1] for s in samples]
    for i in range(len(samples) - 1):
        L = math.hypot(samples[i + 1][0] - samples[i][0],
                       samples[i + 1][1] - samples[i][1])
        ink += L * (samples[i][2] + samples[i + 1][2]) / 2 * base_w
    area = max((max(xs) - min(xs)) * (max(ys) - min(ys)), 1.0)
    return ink / area


def _offsets(samples, widths):
    """中心线 -> 左右偏移点列（斜接，miter 限制防尖刺）。"""
    n = len(samples)
    seg_n = []
    for i in range(n - 1):
        dx = samples[i + 1][0] - samples[i][0]
        dy = samples[i + 1][1] - samples[i][1]
        L = math.hypot(dx, dy) or 1e-6
        seg_n.append((-dy / L, dx / L))
    Lpts, Rpts = [], []
    for i in range(n):
        if i == 0:
            nx, ny = seg_n[0]
            m = 1.0
        elif i == n - 1:
            nx, ny = seg_n[-1]
            m = 1.0
        else:
            ax, ay = seg_n[i - 1]
            bx, by = seg_n[i]
            sx, sy = ax + bx, ay + by
            sl = math.hypot(sx, sy) or 1e-6
            nx, ny = sx / sl, sy / sl
            m = 1.0 / max(nx * ax + ny * ay, 0.75)
        hw = widths[i] / 2 * m
        Lpts.append((samples[i][0] + nx * hw, samples[i][1] + ny * hw))
        Rpts.append((samples[i][0] - nx * hw, samples[i][1] - ny * hw))
    return Lpts, Rpts


def _wind(L, R):
    """统一环绕方向（nonzero 填充要求所有轮廓同向，否则重叠处相消出洞）。"""
    poly = L + R[::-1]
    area = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        area += x0 * y1 - x1 * y0
    return (L, R) if area < 0 else (R, L)


def _emit_smooth(pen, L, R):
    """以 qCurveTo 平滑输出带状轮廓（采样点作控制点、中点作 on-curve）。"""
    def mid(a, b):
        return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    pen.moveTo(L[0])
    for i in range(1, len(L) - 1):
        pen.qCurveTo(L[i], mid(L[i], L[i + 1]))
    pen.lineTo(L[-1])
    pen.lineTo(R[-1])
    for i in range(len(R) - 2, 0, -1):
        pen.qCurveTo(R[i], mid(R[i], R[i - 1]))
    pen.lineTo(R[0])
    pen.closePath()


def _emit_poly(pen, L, R):
    pen.moveTo(L[0])
    for p in L[1:]:
        pen.lineTo(p)
    for p in reversed(R):
        pen.lineTo(p)
    pen.closePath()


def _tangent_scale(samples, i):
    """按该点切线方向给笔宽取向系数：竖 V_SCALE、横 H_SCALE、斜笔 D_SCALE。"""
    n = len(samples)
    if n < 2:
        return V_SCALE
    if i == 0:
        a, b = samples[0], samples[1]
    elif i == n - 1:
        a, b = samples[-2], samples[-1]
    else:
        a, b = samples[i - 1], samples[i + 1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1e-6
    ch = min(1.0, abs(dx) / L)
    cv = min(1.0, abs(dy) / L)
    # 斜笔（横竖各半）取 D_SCALE，纯横/纯竖各取端点值
    if ch > 0.93:
        return H_SCALE
    if cv > 0.93:
        return V_SCALE
    return D_SCALE


def _emit_poly(pen, pts):
    q = _clockwise([(round(x, 1), round(y, 1)) for x, y in pts])
    pen.moveTo(q[0])
    for p in q[1:]:
        pen.lineTo(p)
    pen.closePath()


def _song_h(pen, p0, p1, w):
    """刻本体横画：细横 + 右端顿笔三角 + 左端起笔斜切。"""
    if abs(p0[1] - p1[1]) > 0.6 or abs(p0[0] - p1[0]) < 6:
        return False
    if p0[0] > p1[0]:
        p0, p1 = p1, p0
    x0, y = p0[0], (p0[1] + p1[1]) / 2
    x1 = p1[0]
    h = w / 2
    t = SEAL * w
    pts = [
        (x0 + 0.18 * w, y + h),                 # 上边 左端起
        (x1 - t * 0.25, y + h),                 # 上边 到顿笔前
        (x1 + 0.06 * w, y + h + DING * w * 0.45),  # 顿笔上角
        (x1 + 0.10 * w, y - h * 0.30),          # 顿笔右尖
        (x1 - t * 0.50, y - h - DING * w * 0.62),  # 顿笔下角
        (x0 + 0.30 * w, y - h),                 # 下边 回左
        (x0 - 0.04 * w, y - h * 0.45),          # 左端起笔斜切
    ]
    _emit_poly(pen, pts)
    return True


def _song_v(pen, p0, p1, w):
    """刻本体竖画：粗竖 + 上端顿笔斜切 + 下端垂露。"""
    if abs(p0[0] - p1[0]) > 0.6 or abs(p0[1] - p1[1]) < 6:
        return False
    if p0[1] < p1[1]:
        p0, p1 = p1, p0
    x = (p0[0] + p1[0]) / 2
    y0, y1 = p0[1], p1[1]
    h = w / 2
    t = SEAL * w * 0.62
    pts = [
        (x - h * 0.80, y0 + t),        # 上端 左斜切
        (x + h * 0.92, y0),            # 右上角
        (x + h, y1 + 0.12 * w),        # 右下
        (x + h * 0.55, y1),            # 垂露
        (x - h * 0.55, y1),
        (x - h, y1 + 0.12 * w),
    ]
    _emit_poly(pen, pts)
    return True


def _emit_strip(pen, L, R):
    pen.moveTo(L[0])
    for p in L[1:]:
        pen.lineTo(p)
    for p in reversed(R):
        pen.lineTo(p)
    pen.closePath()


def _rect(p0, p1, w):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return None
    nx, ny = -dy / L * w / 2, dx / L * w / 2
    return [(p0[0] + nx, p0[1] + ny), (p1[0] + nx, p1[1] + ny),
            (p1[0] - nx, p1[1] - ny), (p0[0] - nx, p0[1] - ny)]


def skeleton_to_glyph_v2(strokes, base_w=BASE_W):
    pen = TTGlyphPen(None)
    # 灰度：整字墨迹密度（所有笔画合计）决定统一减细系数
    all_samples = []
    for st in strokes:
        all_samples += _centerline(st)
    density = _density(all_samples, base_w)
    factor = min(1.0, max(FACTOR_MIN, DENSITY0 / density)) if density > 0 else 1.0

    for st in strokes:
        pts, wm = st[0], st[1]
        meta = _meta(st)
        curve = bool(meta.get('curve'))
        samples = _centerline(st)
        widths = []
        for i, s in enumerate(samples):
            osc = _tangent_scale(samples, i)
            wv = base_w * wm * factor * s[2] * osc
            if osc == H_SCALE:
                wv = max(wv, base_w * 0.40)   # 横画绝对下限，防叠乘后成发丝
            widths.append(wv)
        fp = [_flip((s[0], s[1])) for s in samples]
        if len(fp) == 1:
            fp.append((fp[0][0] + 0.1, fp[0][1]))
            widths.append(widths[0])
        # 横/竖直笔：刻本体（细横顿笔、粗竖顿笔）
        if not curve and len(fp) == 2 and abs(widths[0] - widths[1]) < 1e-6:
            w2 = max(widths[0], base_w * 0.28)
            if _song_h(pen, fp[0], fp[1], w2):
                continue
            if _song_v(pen, fp[0], fp[1], w2):
                continue
            q = _rect(fp[0], fp[1], w2)
            if q is None:
                continue
            _emit_poly(pen, q)
            continue
        L, R = _offsets(fp, widths)
        L = [(round(x, 1), round(y, 1)) for x, y in L]
        R = [(round(x, 1), round(y, 1)) for x, y in R]
        L, R = _wind(L, R)
        if curve:
            _emit_smooth(pen, L, R)
        else:
            _emit_strip(pen, L, R)
    return pen.glyph()


# ---------------------------------------------------------------- 刻本体 v3
# 每笔 = 中轴 + 沿轴宽度曲线（端部顿/收尖）+ 圆角 join 双侧轮廓。
# 与 v2 的差别：无 miter 尖刺（折角用定半径圆弧，不自交出洞），
# 端帽按书写方向切斜（横右顿、竖上顿、撇出尖、捺带脚），笔画互相微重叠封接缝。
KE_BW = 78          # 基础笔宽（刻体比几何黑体细）
KE_H = 0.56         # 横画宽度系数
KE_V = 1.00         # 竖画宽度系数
KE_D = 0.78         # 斜笔宽度系数
KE_OVER = 0.32      # 端部沿轴重叠（封接缝）
KE_STEP = 11.0      # 中轴重采样间距

# 字面统一（见 skeleton_to_glyph 末尾）：所有字等比归到同一字面并居中。
# 只缩中轴、不动笔宽，所以小字放大不会变粗；FACE_GROW 是放大上限。
FACE_W, FACE_H = 850.0, 800.0
FACE_CX, FACE_CY = 500.0, 470.0
FACE_GROW = 1.10


def _ke_resample(pts, wms, step=KE_STEP):
    if len(pts) < 2:
        return pts, wms
    out_p = [pts[0]]
    out_w = [wms[0]]
    acc = 0.0
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg < 1e-9:
            continue
        t = 0.0
        while True:
            need = (step - acc) / seg
            if t + need >= 1.0:
                break
            t += need
            acc = 0.0
            out_p.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
            out_w.append(wms[i] + (wms[i + 1] - wms[i]) * t)
        acc += (1.0 - t) * seg
    out_p.append(pts[-1])
    out_w.append(wms[-1])
    return out_p, out_w


def _ke_kind(pts, wms):
    if len(pts) < 2:
        return 'dot'
    dx = pts[-1][0] - pts[0][0]
    dy = pts[-1][1] - pts[0][1]
    L = math.hypot(dx, dy) or 1e-6
    if abs(dy) < 0.16 * L:
        return 'h'
    if abs(dx) < 0.16 * L:
        return 'v'
    if L < 260 and wms[0] > 1.05:
        return 'dot'
    if wms[-1] < 0.45:
        return 'pie'
    if wms[-1] > 1.10:
        return 'na'
    return 'other'


def _ke_widths(pts, w, kind):
    """沿轴宽度曲线：端部加厚（顿/捺脚）或收尖。"""
    n = len(pts)
    if n < 2:
        return w
    cum = [0.0]
    for i in range(n - 1):
        cum.append(cum[-1] + math.hypot(pts[i + 1][0] - pts[i][0],
                                        pts[i + 1][1] - pts[i][1]))
    total = cum[-1] or 1e-6
    out = list(w)
    if kind == 'h':
        span = min(0.42 * total, 36.0)
        for i in range(n):
            u = min(cum[i], total - cum[i])
            if u < span:
                k = 1.0 - u / span
                out[i] = w[i] * (1.0 + 0.30 * k if cum[i] < total / 2 else 1.0 + 0.55 * k)
    elif kind == 'v':
        span = min(0.35 * total, 30.0)
        for i in range(n):
            u = cum[i]
            if u < span:
                out[i] = w[i] * (1.0 + 0.10 * (1.0 - u / span))
    elif kind == 'na':
        span = min(0.35 * total, 55.0)
        for i in range(n):
            u = total - cum[i]
            if u < span:
                out[i] = w[i] * (1.0 + 0.45 * (1.0 - u / span))
    elif kind == 'dot':
        span = min(0.55 * total, 60.0)
        for i in range(n):
            u = cum[i]
            if u < span:
                out[i] = w[i] * (1.0 + 0.30 * (1.0 - u / span))
    return out


def _ke_sides(pts, half):
    """两侧轮廓：逐边偏移 + 折点定半径圆角 join（不自交，不削角）。"""
    n = len(pts)
    if n < 2:
        return list(pts), list(pts)
    seg = []
    for i in range(n - 1):
        dx = pts[i + 1][0] - pts[i][0]
        dy = pts[i + 1][1] - pts[i][1]
        L = math.hypot(dx, dy) or 1e-6
        seg.append((-dy / L, dx / L))
    Lp = [(pts[0][0] + seg[0][0] * half[0], pts[0][1] + seg[0][1] * half[0])]
    Rp = [(pts[0][0] - seg[0][0] * half[0], pts[0][1] - seg[0][1] * half[0])]
    for i in range(1, n - 1):
        cx, cy = pts[i]
        r = half[i]
        a = seg[i - 1]
        b = seg[i]
        cross = a[0] * b[1] - a[1] * b[0]
        for acc, s in ((Lp, 1.0), (Rp, -1.0)):
            if abs(cross) < 0.035:
                acc.append((cx + s * a[0] * r, cy + s * a[1] * r))
                continue
            th0 = math.atan2(s * a[1], s * a[0])
            th1 = math.atan2(s * b[1], s * b[0])
            d = th1 - th0
            while d > math.pi:
                d -= 2 * math.pi
            while d < -math.pi:
                d += 2 * math.pi
            for k in range(5):
                t = th0 + d * k / 4
                acc.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    ex, ey = seg[-1]
    Lp.append((pts[-1][0] + ex * half[-1], pts[-1][1] + ey * half[-1]))
    Rp.append((pts[-1][0] - ex * half[-1], pts[-1][1] - ey * half[-1]))
    return Lp, Rp


def _ke_caps(Lp, Rp, pts, w, kind):
    """端帽：按书写方向把两端切斜 / 拉出捺脚 / 收尖。"""
    if len(pts) < 2:
        return Lp, Rp

    def unit(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1e-6
        return dx / L, dy / L

    if kind == 'h':
        ux, uy = unit(pts[-2], pts[-1])
        Lp[-1] = (Lp[-1][0] + ux * 0.32 * w, Lp[-1][1] + uy * 0.32 * w)
        Rp[-1] = (Rp[-1][0] + ux * 0.22 * w, Rp[-1][1] + uy * 0.22 * w)
        vx, vy = unit(pts[1], pts[0])
        Lp[0] = (Lp[0][0] + vx * 0.18 * w, Lp[0][1] + vy * 0.18 * w)
        Rp[0] = (Rp[0][0] + vx * 0.10 * w, Rp[0][1] + vy * 0.10 * w)
    elif kind == 'v':
        ux, uy = unit(pts[1], pts[0])
        Lp[0] = (Lp[0][0] + ux * 0.18 * w, Lp[0][1] + uy * 0.18 * w)
        Rp[0] = (Rp[0][0] + ux * 0.28 * w, Rp[0][1] + uy * 0.28 * w)
        vx, vy = unit(pts[-2], pts[-1])
        Lp[-1] = (Lp[-1][0] + vx * 0.28 * w, Lp[-1][1] + vy * 0.28 * w)
        Rp[-1] = (Rp[-1][0] + vx * 0.28 * w, Rp[-1][1] + vy * 0.28 * w)
    elif kind == 'na':
        ux, uy = unit(pts[-2], pts[-1])
        Lp[-1] = (Lp[-1][0] + ux * 0.10 * w, Lp[-1][1] + uy * 0.10 * w)
        Rp[-1] = (Rp[-1][0] + ux * 0.30 * w, Rp[-1][1] + uy * 0.30 * w)
        vx, vy = unit(pts[1], pts[0])
        Lp[0] = (Lp[0][0] + vx * KE_OVER * w, Lp[0][1] + vy * KE_OVER * w)
        Rp[0] = (Rp[0][0] + vx * KE_OVER * w, Rp[0][1] + vy * KE_OVER * w)
    elif kind == 'pie':
        ux, uy = unit(pts[-2], pts[-1])
        tip = (pts[-1][0] + ux * 0.10 * w, pts[-1][1] + uy * 0.10 * w)
        Lp[-1] = tip
        Rp[-1] = tip
        vx, vy = unit(pts[1], pts[0])
        Lp[0] = (Lp[0][0] + vx * KE_OVER * w, Lp[0][1] + vy * KE_OVER * w)
        Rp[0] = (Rp[0][0] + vx * KE_OVER * w, Rp[0][1] + vy * KE_OVER * w)
    elif kind == 'dot':
        ux, uy = unit(pts[-2], pts[-1])
        Lp[-1] = (Lp[-1][0] + ux * 0.05 * w, Lp[-1][1] + uy * 0.05 * w)
        Rp[-1] = (Rp[-1][0] + ux * 0.05 * w, Rp[-1][1] + uy * 0.05 * w)
    else:
        ux, uy = unit(pts[-2], pts[-1])
        Lp[-1] = (Lp[-1][0] + ux * KE_OVER * w, Lp[-1][1] + uy * KE_OVER * w)
        Rp[-1] = (Rp[-1][0] + ux * KE_OVER * w, Rp[-1][1] + uy * KE_OVER * w)
        vx, vy = unit(pts[1], pts[0])
        Lp[0] = (Lp[0][0] + vx * KE_OVER * w, Lp[0][1] + vy * KE_OVER * w)
        Rp[0] = (Rp[0][0] + vx * KE_OVER * w, Rp[0][1] + vy * KE_OVER * w)
    return Lp, Rp


def _ke_emit(pen, Lp, Rp, smooth=True):
    def mid(a, b):
        return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    pen.moveTo(Lp[0])
    if smooth:
        for i in range(1, len(Lp) - 1):
            pen.qCurveTo(Lp[i], mid(Lp[i], Lp[i + 1]))
        pen.lineTo(Lp[-1])
    else:
        for p in Lp[1:]:
            pen.lineTo(p)
    pen.lineTo(Rp[-1])
    if smooth:
        for i in range(len(Rp) - 2, 0, -1):
            pen.qCurveTo(Rp[i], mid(Rp[i], Rp[i - 1]))
        pen.lineTo(Rp[0])
    else:
        for p in Rp[-2::-1]:
            pen.lineTo(p)
    pen.closePath()


def _ke_safe_shrink(strokes, base_w):
    """端帽会沿轴延出，个别贴边字会超框：按整字等比微缩回安全区。"""
    pad = 0.60 * base_w
    xs, ys = [], []
    for st in strokes:
        for p in st[0]:
            xs.append(p[0])
            ys.append(p[1])
    if not xs:
        return strokes
    lo, hi = 0.0, 1000.0
    x0, x1 = min(xs) - pad, max(xs) + pad
    y0, y1 = min(ys) - pad, max(ys) + pad
    sx = (hi - lo) / (x1 - x0) if x1 - x0 > (hi - lo) else 1.0
    sy = (hi - lo) / (y1 - y0) if y1 - y0 > (hi - lo) else 1.0
    s = min(sx, sy, 1.0)
    if s >= 0.999:
        return strokes
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    out = []
    for st in strokes:
        np_ = [[cx + (px - cx) * s, cy + (py - cy) * s] for px, py in st[0]]
        out.append([np_, st[1]] + ([st[2]] if len(st) > 2 else []))
    return out


def skeleton_to_glyph(strokes, base_w=KE_BW):
    """刻本体 v3：中轴 + 宽度曲线 + 端帽 + 圆角 join。"""
    all_samples = []
    for st in strokes:
        all_samples += _centerline(st)
    density = _density(all_samples, base_w)
    factor = min(1.0, max(FACTOR_MIN, DENSITY0 / density)) if density > 0 else 1.0

    scale_of = {'h': KE_H, 'v': KE_V, 'na': KE_D, 'pie': KE_D, 'dot': 0.95, 'other': KE_D}
    parts = []
    for st in strokes:
        samples = _centerline(st)
        pts = [(s[0], s[1]) for s in samples]
        wms = [st[1] * factor * s[2] for s in samples]
        pts, wms = _ke_resample(pts, wms)
        kind = _ke_kind(pts, wms)
        w = [base_w * m * scale_of[kind] for m in wms]
        w = _ke_widths(pts, w, kind)
        half = [x / 2 for x in w]
        Lp, Rp = _ke_sides(pts, half)
        Lp, Rp = _ke_caps(Lp, Rp, pts, sum(w) / len(w), kind)
        Lf = [_flip(p) for p in Lp]
        Rf = [_flip(p) for p in Rp]
        poly = Lf + Rf[::-1]
        area = sum(poly[i][0] * poly[(i + 1) % len(poly)][1]
                   - poly[(i + 1) % len(poly)][0] * poly[i][1]
                   for i in range(len(poly)))
        if area > 0:
            Lf, Rf = Rf, Lf
        parts.append((Lf, Rf, kind))

    # 端帽/斜笔偏移会让个别贴边字超框：按真实轮廓包围盒整体归位
    xs = [p[0] for Lf, Rf, _ in parts for p in Lf + Rf]
    ys = [p[1] for Lf, Rf, _ in parts for p in Lf + Rf]
    if xs:
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)

        # 字面统一：把墨迹等比归到 FACE 框并居中。
        # 只缩放中轴坐标、不动笔宽（笔宽由 base_w 独立给出），所以小字放大后
        # 笔画不会跟着变粗；上限 FACE_GROW 防止「一」「二」这类少笔字被撑成巨无霸。
        s = min(FACE_W / max(x1 - x0, 1e-6), FACE_H / max(y1 - y0, 1e-6), FACE_GROW)
        if abs(s - 1.0) > 0.004:
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            parts = [([(cx + (px - cx) * s, cy + (py - cy) * s) for px, py in Lf],
                      [(cx + (px - cx) * s, cy + (py - cy) * s) for px, py in Rf], k)
                     for Lf, Rf, k in parts]
            xs = [p[0] for Lf, Rf, _ in parts for p in Lf + Rf]
            ys = [p[1] for Lf, Rf, _ in parts for p in Lf + Rf]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        # 归到字面中心（FACE_CX / FACE_CY），再给夹紧量让超框字回界内
        tx = FACE_CX - (x0 + x1) / 2
        ty = FACE_CY - (y0 + y1) / 2
        x0, x1, y0, y1 = x0 + tx, x1 + tx, y0 + ty, y1 + ty
        dx = tx + max(0.0, -x0) - max(0.0, x1 - 1000.0)
        dy = ty + max(0.0, -120.0 - y0) - max(0.0, y1 - 880.0)
        if abs(dx) > 1e-6 or abs(dy) > 1e-6:
            parts = [([(px + dx, py + dy) for px, py in Lf],
                      [(px + dx, py + dy) for px, py in Rf], k)
                     for Lf, Rf, k in parts]

    pen = TTGlyphPen(None)
    for Lf, Rf, kind in parts:
        _ke_emit(pen, Lf, Rf, smooth=(kind != 'other'))
    return pen.glyph()