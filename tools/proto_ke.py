# -*- coding: utf-8 -*-
"""刻本体笔形原型（P3 试验，不进主构建）。

新表示：每笔 = 中轴 + 沿轴宽度曲线 + 端帽形状（斜切/顿/出尖/捺脚）。
轮廓用圆角带（无 miter 尖刺）+ qCurveTo 平滑输出，笔画端部按书写方向加帽。

用法：
    python tools/proto_ke.py 永水木心之也 --out proto_ke.ttf
"""
import sys, math, pathlib
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from engine import Assembler, load_decomp, full_skeleton, ROOT
from components import COMPONENTS
from render import _centerline, _meta, UPM, ASCENT, DESCENT, BASE_W

FONT_FAMILY = 'ZiXing Ke'
FONT_CN = '字形刻体'
VERSION = '0.1'
AUTHOR = '陈柏林'

STEP = 11.0         # 中轴重采样间距（设计单位）
H_W = 0.56          # 横画宽度（相对 BASE_W）
V_W = 1.00          # 竖画宽度
D_W = 0.78          # 斜笔宽度
OVER = 0.32         # 笔画端部沿轴互相覆盖（封接缝）
BW = 66             # 基础笔宽（刻体比黑体细）


def _resample(pts, wms, step=STEP):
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


def _kind(pts, wms):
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


def _boost(pts, w, kind):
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
                out[i] = w[i] * (1.0 + 0.26 * k if cum[i] < total / 2 else 1.0 + 1.05 * k)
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


def _offsets(pts, half):
    """两侧轮廓：逐边偏移 + 折点圆角 join（固定半径，避免 miter 自交出洞）。"""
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
            steps = 4
            for k in range(steps + 1):
                t = th0 + d * k / steps
                acc.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    ex, ey = seg[-1]
    Lp.append((pts[-1][0] + ex * half[-1], pts[-1][1] + ey * half[-1]))
    Rp.append((pts[-1][0] - ex * half[-1], pts[-1][1] - ey * half[-1]))
    return Lp, Rp


def _cap(Lp, Rp, pts, w, kind):
    """端帽：按书写方向把两端切斜 / 拉出捺脚 / 收尖。"""
    n = len(pts)
    if n < 2:
        return Lp, Rp

    def unit(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1e-6
        return dx / L, dy / L

    if kind == 'h':
        # 末端顿笔：两端都延出，上边多延形成轻微斜切
        ux, uy = unit(pts[-2], pts[-1])
        Lp[-1] = (Lp[-1][0] + ux * 0.32 * w, Lp[-1][1] + uy * 0.32 * w)
        Rp[-1] = (Rp[-1][0] + ux * 0.22 * w, Rp[-1][1] + uy * 0.22 * w)
        # 起笔：对称延出，封住接缝
        vx, vy = unit(pts[1], pts[0])
        Lp[0] = (Lp[0][0] + vx * 0.18 * w, Lp[0][1] + vy * 0.18 * w)
        Rp[0] = (Rp[0][0] + vx * 0.10 * w, Rp[0][1] + vy * 0.10 * w)
    elif kind == 'v':
        # 上端顿笔：对称延出，左侧多延形成斜切
        ux, uy = unit(pts[1], pts[0])
        Lp[0] = (Lp[0][0] + ux * 0.18 * w, Lp[0][1] + uy * 0.18 * w)
        Rp[0] = (Rp[0][0] + ux * 0.28 * w, Rp[0][1] + uy * 0.28 * w)
        # 下端垂露：平切延出
        vx, vy = unit(pts[-2], pts[-1])
        Lp[-1] = (Lp[-1][0] + vx * 0.28 * w, Lp[-1][1] + vy * 0.28 * w)
        Rp[-1] = (Rp[-1][0] + vx * 0.28 * w, Rp[-1][1] + vy * 0.28 * w)
    elif kind == 'na':
        # 捺脚：下端平切延出，形成捺脚
        ux, uy = unit(pts[-2], pts[-1])
        Lp[-1] = (Lp[-1][0] + ux * 0.10 * w, Lp[-1][1] + uy * 0.10 * w)
        Rp[-1] = (Rp[-1][0] + ux * 0.30 * w, Rp[-1][1] + uy * 0.30 * w)
        vx, vy = unit(pts[1], pts[0])
        Lp[0] = (Lp[0][0] + vx * OVER * w, Lp[0][1] + vy * OVER * w)
        Rp[0] = (Rp[0][0] + vx * OVER * w, Rp[0][1] + vy * OVER * w)
    elif kind == 'pie':
        # 出尖：末端两侧收到一点
        ux, uy = unit(pts[-2], pts[-1])
        tip = (pts[-1][0] + ux * 0.10 * w, pts[-1][1] + uy * 0.10 * w)
        Lp[-1] = tip
        Rp[-1] = tip
        vx, vy = unit(pts[1], pts[0])
        Lp[0] = (Lp[0][0] + vx * OVER * w, Lp[0][1] + vy * OVER * w)
        Rp[0] = (Rp[0][0] + vx * OVER * w, Rp[0][1] + vy * OVER * w)
    elif kind == 'dot':
        # 点：饱满楔形，末端收窄而不是收成尖
        ux, uy = unit(pts[-2], pts[-1])
        Lp[-1] = (Lp[-1][0] + ux * 0.05 * w, Lp[-1][1] + uy * 0.05 * w)
        Rp[-1] = (Rp[-1][0] + ux * 0.05 * w, Rp[-1][1] + uy * 0.05 * w)
    else:
        # 折笔/复合笔：两端都延，封接缝
        ux, uy = unit(pts[-2], pts[-1])
        Lp[-1] = (Lp[-1][0] + ux * OVER * w, Lp[-1][1] + uy * OVER * w)
        Rp[-1] = (Rp[-1][0] + ux * OVER * w, Rp[-1][1] + uy * OVER * w)
        vx, vy = unit(pts[1], pts[0])
        Lp[0] = (Lp[0][0] + vx * OVER * w, Lp[0][1] + vy * OVER * w)
        Rp[0] = (Rp[0][0] + vx * OVER * w, Rp[0][1] + vy * OVER * w)
    return Lp, Rp


def _emit(pen, Lp, Rp, smooth=True):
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


def stroke_to_outline(st, base_w=BW):
    samples = _centerline(st)
    meta = _meta(st)
    prof = meta.get('w')
    pts = [(s[0], s[1]) for s in samples]
    wms = [st[1] * s[2] for s in samples]
    pts, wms = _resample(pts, wms)
    kind = _kind(pts, wms)
    scale = {'h': H_W, 'v': V_W, 'na': D_W, 'pie': D_W, 'dot': 0.95, 'other': D_W}[kind]
    w = [base_w * m * scale for m in wms]
    w = _boost(pts, w, kind)
    half = [x / 2 for x in w]
    Lp, Rp = _offsets(pts, half)
    Lp, Rp = _cap(Lp, Rp, pts, sum(w) / len(w), kind)
    return Lp, Rp, kind


def skeleton_to_glyph_v3(strokes):
    pen = TTGlyphPen(None)
    for st in strokes:
        Lp, Rp, kind = stroke_to_outline(st)
        # 字体坐标 y 向上翻转
        Lf = [(x, ASCENT - y) for x, y in Lp]
        Rf = [(x, ASCENT - y) for x, y in Rp]
        poly = Lf + Rf[::-1]
        area = sum(poly[i][0] * poly[(i + 1) % len(poly)][1]
                   - poly[(i + 1) % len(poly)][0] * poly[i][1]
                   for i in range(len(poly)))
        if area > 0:
            Lf, Rf = Rf, Lf
        _emit(pen, Lf, Rf, smooth=(kind != 'other'))
    return pen.glyph()


def build(chars, out_name='proto_ke.ttf'):
    decomp = load_decomp()
    asm = Assembler(COMPONENTS, decomp)
    glyphs = {}
    cmap = {}
    metrics = {}
    pen = TTGlyphPen(None)
    glyphs['.notdef'] = pen.glyph()
    glyphs['space'] = pen.glyph()
    cmap[0x20] = 'space'
    metrics['.notdef'] = (UPM, 0)
    metrics['space'] = (UPM, 0)
    ok = []
    for ch in chars:
        sk = full_skeleton(asm, ch)
        if sk is None:
            continue
        name = 'uni%04X' % ord(ch)
        glyphs[name] = skeleton_to_glyph_v3(sk)
        cmap[ord(ch)] = name
        metrics[name] = (UPM, 60)
        ok.append(ch)
    fb = FontBuilder(UPM, isTTF=True)
    order = ['.notdef', 'space'] + [n for n in glyphs if n not in ('.notdef', 'space')]
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=ASCENT, descent=DESCENT)
    fb.setupNameTable({
        'familyName': FONT_FAMILY,
        'styleName': 'Regular',
        'uniqueFontIdentifier': f'{FONT_FAMILY} {VERSION}',
        'fullName': f'{FONT_FAMILY} Regular',
        'psName': 'ZiXingKe-Regular',
        'version': f'Version {VERSION}',
        'description': '刻本体笔形原型（100% 自研骨架）。',
        'manufacturer': AUTHOR,
        'designer': AUTHOR,
        'licenseDescription': 'CC0 1.0 Universal',
    })
    nt = fb.font['name']
    for nid in (1, 4, 16):
        nt.setName(FONT_CN, nid, 3, 1, 0x804)
    fb.setupOS2(sTypoAscender=ASCENT, sTypoDescender=DESCENT, usWinAscent=ASCENT,
                usWinDescent=-DESCENT, fsType=0)
    fb.setupPost()
    fb.setupHead(unitsPerEm=UPM)
    out = ROOT / 'dist' / out_name
    fb.save(out)
    print(f'built {out.name}: {len(ok)} glyphs: {"".join(ok)}')
    return out


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    out = 'proto_ke.ttf'
    if '--out' in sys.argv:
        out = sys.argv[sys.argv.index('--out') + 1]
        args = [a for a in args if a != out]
    chars = ''.join(args) or '永'
    if chars.startswith('@'):
        chars = ''.join(pathlib.Path(chars[1:]).read_text(encoding='utf-8').split())
    build(chars, out)
