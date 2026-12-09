# -*- coding: utf-8 -*-
"""
字形项目 · 拼字引擎（100% 自研）
--------------------------------
坐标约定：设计空间 1000x1000，y 向下（0=顶，1000=底）。
部件骨架 = 笔画折线列表，每笔 [ [[x,y],...], 宽度倍率 ]。

拆字表格式（data/decomp/*.txt，每行一条）：
    明=⿰日月          基本结构分解
    好=⿰女子 42       可选：首部件占比（百分比，仅 ⿰/⿱ 支持）
    回=⿴囗口@[...]    可选：完整子框覆写（分号分隔 x,y,w,h）
结构操作符：⿰⿱⿲⿳⿴⿵⿶⿷⿸⿹⿺⿻
基础部件直接来自 components.py，无需拆字条目。
"""
import json, pathlib, re, math

# 位置变体扩展库：导入即向 components.COMPONENTS 增量注册（缺库时静默跳过）
try:
    import components_extra  # noqa: F401
except ImportError:
    pass

ROOT = pathlib.Path(__file__).resolve().parent.parent
OPS = set('⿰⿱⿲⿳⿴⿵⿶⿷⿸⿹⿺⿻')
ARITY = {'⿰':2,'⿱':2,'⿲':3,'⿳':3,'⿴':2,'⿵':2,'⿶':2,'⿷':2,
         '⿸':2,'⿹':2,'⿺':2,'⿻':2}

# 默认子框 (x, y, w, h)，父空间 1000x1000
# 窄左旁占比表（%）：⿰ 未显式给比例时按左件类型自动分配，
# 避免一律 47% 把窄旁撑宽、把右件挤扁（蕴 的纟、啊 的阝即此因）
LEFT_PCT = {
    '亻': 36, '彳': 34, '氵': 30, '冫': 30, '扌': 32, '忄': 30, '讠': 30,
    '纟': 29, '糹': 29, '阝': 32, '卩': 30, '女': 34, '土': 34, '王': 34,
    '口': 30, '日': 34, '目': 34, '月': 36, '石': 36, '歹': 32, '弓': 34,
    '子': 34, '又': 38, '臣': 55, '监头': 44, '木': 38, '禾': 36, '米': 36, '火': 36, '金': 34, '釒': 34,
    '牛': 34, '牜': 34, '车': 36, '衤': 32, '礻': 32, '犭': 32, '饣': 30,
    '马': 42, '鱼': 42, '鸟': 42, '酉': 42, '骨': 42, '齿': 42, '耳': 36,
    '足': 38, '走': 38, '辶': 0, '廴': 0, '纟纟': 29, '火火': 36,
}


def default_boxes(op, ratio=None):
    if op == '⿰':
        r = ratio if ratio else 47
        gap = 100
        lw = 1000 * r / 100 - gap / 2
        rw = 1000 - lw - gap
        return [(0, 0, lw, 1000), (lw + gap, 0, rw, 1000)]
    if op == '⿱':
        r = ratio if ratio else 47
        gap = 100
        th = 1000 * r / 100 - gap / 2
        bh = 1000 - th - gap
        return [(0, 0, 1000, th), (0, th + gap, 1000, bh)]
    if op == '⿲':
        w = (1000 - 2 * 30) / 3
        return [(0, 0, w, 1000), (w + 30, 0, w, 1000), (2 * (w + 30), 0, w, 1000)]
    if op == '⿳':
        # 三段不能等分：⿳ 的字绝大多数是「小头 + 中段 + 大底座」（赢嬴瀛、
        # 意章童、曼），三等分会把底座压成三条竖线。28/28/44 是宋体的常态。
        gap = 30
        avail = 1000 - 2 * gap
        h1 = avail * 0.28
        h2 = avail * 0.28
        h3 = avail - h1 - h2
        return [(0, 0, 1000, h1), (0, h1 + gap, 1000, h2),
                (0, h1 + h2 + 2 * gap, 1000, h3)]
    if op == '⿴':  # 全包围
        return [(0, 0, 1000, 1000), (190, 190, 620, 620)]
    if op == '⿵':  # 上包下（同、风）
        return [(0, 0, 1000, 1000), (210, 240, 580, 660)]
    if op == '⿶':  # 下包上（凶、画）
        return [(0, 0, 1000, 1000), (210, 90, 580, 620)]
    if op == '⿷':  # 左包右（区、医）
        return [(0, 0, 1000, 1000), (260, 190, 640, 620)]
    if op == '⿸':  # 左上包（病、居）
        return [(0, 0, 1000, 1000), (330, 320, 630, 640)]
    if op == '⿹':  # 右上包（式、戒）
        return [(0, 0, 1000, 1000), (40, 330, 590, 630)]
    if op == '⿺':  # 左下包（这、建）
        return [(0, 0, 1000, 1000), (310, 40, 650, 680)]
    if op == '⿻':  # 叠加
        return [(0, 0, 1000, 1000), (0, 0, 1000, 1000)]
    raise ValueError(op)

def parse_expr(s, keys=()):
    """解析 IDS 前缀表达式 -> (op, [子表达式]) 或 叶节点字符串。
    keys: 已知的多字符部件键（按长度降序），叶子位置优先匹配。"""
    s = s.strip()
    if not s:
        raise ValueError('empty expr')
    if s[0] not in OPS:
        if s.startswith('{'):
            end = s.index('}')
            return s[1:end], s[end+1:]
        return s[0], s[1:]
    op = s[0]
    n = ARITY[op]
    kids = []
    rest = s[1:]
    for _ in range(n):
        node, rest = parse_expr(rest, keys)
        kids.append(node)
    return (op, kids), rest

def load_decomp(extra_keys=()):
    keys = sorted({k for k in extra_keys if len(k) > 1}, key=len, reverse=True)
    table = {}
    for f in sorted((ROOT / 'data' / 'decomp').glob('*.txt')):
        for line in f.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            ch, expr = line.split('=', 1)
            ratio = None
            boxes = None
            # @[框;框] 允许出现在表达式之后任意位置，可与比例共存：
            #   回=⿴囗口@[0,0,1000,1000;210,210,580,580]
            #   监=⿱⿰臣𠂉皿@[0,0,1000,690;60,720,880,280] 72
            m = re.search(r'@\[([^\]]+)\]', expr)
            if m:
                boxes = [tuple(float(v) for v in b.split(','))
                         for b in m.group(1).split(';')]
                expr = expr[:m.start()] + ' ' + expr[m.end():]
            parts = expr.split()
            expr = parts[0]
            if len(parts) > 1:
                ratio = float(parts[1])
            node, rest = parse_expr(expr)
            if rest.strip():
                raise ValueError(f'{ch}: trailing {rest!r}')
            table[ch] = (node, ratio, boxes)
    return table

def stroke_meta(st):
    """笔画第三元素（可选）= 曲线/笔宽渐变元信息 dict；缺省为纯折线等宽。"""
    return st[2] if len(st) > 2 and isinstance(st[2], dict) else {}

def on_points(st):
    """骨架点列中的 on-curve 点。curve 笔画点列为 [on,off,on,off,...]。"""
    pts = st[0]
    if stroke_meta(st).get('curve'):
        return pts[0::2]
    return pts

def _seg_extrema(p0, c, p1):
    """二次贝塞尔段真实包围盒（含端点与 t∈(0,1) 极值点）。"""
    xs = [p0[0], p1[0]]
    ys = [p0[1], p1[1]]
    for a, b, cc, out in ((p0[0], c[0], p1[0], xs), (p0[1], c[1], p1[1], ys)):
        den = a - 2 * b + cc
        if abs(den) > 1e-9:
            t = (a - b) / den
            if 0 < t < 1:
                out.append((1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * cc)
    return xs, ys

def bbox(strokes):
    xs, ys = [], []
    for st in strokes:
        pts = st[0]
        if stroke_meta(st).get('curve'):
            for i in range(0, len(pts) - 2, 2):
                sx, sy = _seg_extrema(pts[i], pts[i + 1], pts[i + 2])
                xs += sx
                ys += sy
        else:
            xs += [p[0] for p in pts]
            ys += [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)

# 这些部件是"点"类，拼装时保持形状不拉伸，按比例放置
PRESERVE = {'丶'}
# 封闭框格部件：禁止被非等比拉成竖长条/扁条（口 囗 日 目 田 白 曰 且 …）
SQUARE_PARTS = frozenset('口囗日目田白曰旦且巴巳甲由申电皿四')
# 头部扁件：字形设计上本就靠极端横压（艹⺮宀…），不限制拉伸比
FLAT_PARTS = frozenset('艹⺮宀穴冖罒覀雨髟彐彑丷')
# 底座件：作为 ⿱ 下件时本就宽扁，卡方圆比例会把底座压窄、整字下半发空（蓝 的皿 452 宽）
BASE_PARTS = frozenset('皿血灬心儿八')
# ⿲ 中间窄件：列宽固定 26%，配合 @middle 窄位骨架使用
NARROW_MIDDLE = frozenset('瓜刂讠纟丿丨丶')
# ⿰ 右件里「横向展开、笔画又少」的字：通高会被拉成一根竖钩，改占 90% 高居中
RIGHT_SHORT = frozenset('也己已巳巴几儿九匕力刀乃乙')

BASE_W = 86          # 与 render.BASE_W 一致（设计单位笔宽）
LOCAL_D0 = 0.45      # 部件级目标墨迹密度（刻体横已细，防过度减细成发丝）
LOCAL_MIN = 0.55     # 局部减细下限


def _ink_area(strokes, s):
    """部件缩放后近似墨迹面积 = Σ(中心线长 * 笔宽)。s 为平均缩放比。"""
    tot = 0.0
    for st in strokes:
        pts = on_points(st)
        L = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))
        tot += L * s * BASE_W * st[1]
    return tot

# 包围类操作符（内框自适应）
ENC = {chr(c) for c in range(0x2FF4, 0x2FFB)}  # IDS enclosure ops


def _has_diagonal(strokes):
    """是否含斜笔/曲线（撇捺点钩）。纯横竖框格部件允许非等比拉伸。"""
    for st in strokes:
        if stroke_meta(st).get('curve'):
            return True
        pts = st[0]
        for a, b in zip(pts, pts[1:]):
            if abs(b[0] - a[0]) > 12 and abs(b[1] - a[1]) > 12:
                return True
    return False


def _role(op, idx):
    if op == '⿰':
        return ('left', 'right')[idx]
    if op == '⿱':
        return ('top', 'bottom')[idx]
    if op == '⿲':
        return ('left', 'middle', 'right')[idx]
    if op == '⿳':
        return ('top', 'middle', 'bottom')[idx]
    if op in ENC or op == '⿻':
        return 'outer' if idx == 0 else 'inner'
    return None


def fit(strokes, box, pad=0, preserve=False, max_ratio=4.5, thin=True, ratio_cap=None):
    """把部件骨架按自身墨迹包围盒拉伸到目标框。笔宽保持恒定（黑体特性）。
    含斜笔部件若拉伸比超出 [1/max_ratio, max_ratio]，改等比缩放+居中，防压扁。
    thin=True 时按部件局部墨迹密度减细（被包密件防实心黑块）；整字 fit 传 False。"""
    x, y, w, h = box
    x += pad; y += pad; w -= 2 * pad; h -= 2 * pad
    bx0, by0, bx1, by1 = bbox(strokes)
    bw = bx1 - bx0
    bh = by1 - by0
    sx = w / max(bw, 40)
    sy = h / max(bh, 40)
    ox, oy = 0.0, 0.0
    if bw < 40:            # 纯竖线：水平居中
        ox = w / 2
        sx = sy if bh >= 40 else min(sx, sy)
    if bh < 40:            # 纯横线：垂直居中
        oy = h / 2
        sy = sx if bw >= 40 else min(sx, sy)
    if preserve:
        s = min(sx, sy)
        ox = (w - bw * s) / 2
        oy = (h - bh * s) / 2
        sx = sy = s
    elif _has_diagonal(strokes):
        # 只限制被过度拉伸的那一维，另一维仍填满子框，避免整件缩小后留大片空白
        r = sx / max(sy, 1e-6)
        if r > max_ratio:
            sx = sy * max_ratio
            ox = (w - bw * sx) / 2
        elif r < 1.0 / max_ratio:
            sy = sx * max_ratio
            oy = (h - bh * sy) / 2
    elif ratio_cap:
        # 纯横竖部件中的封闭框格（口/日/酉…）：超出比例上限就等比约束，
        # 否则会被拉成竖长条或扁条（啊 的口 220×546、醇 的酉 343×858 即此因）
        r = sx / max(sy, 1e-6)
        if r > ratio_cap:
            sx = sy * ratio_cap
            ox = (w - bw * sx) / 2
        elif r < 1.0 / ratio_cap:
            sy = sx * ratio_cap
            oy = (h - bh * sy) / 2
    lf = 1.0
    if thin and not preserve:
        dens = _ink_area(strokes, (sx + sy) / 2) / max(w * h, 1.0)
        if dens > LOCAL_D0:
            lf = max(LOCAL_MIN, LOCAL_D0 / dens)
    out = []
    for st in strokes:
        pts, wm = st[0], st[1]
        np = [[x + ox + (px - bx0) * sx, y + oy + (py - by0) * sy] for px, py in pts]
        out.append([np, wm * lf] + ([st[2]] if len(st) > 2 else []))
    return out

class Assembler:
    def __init__(self, components, decomp):
        self.comp = components
        self.decomp = decomp
        self.missing = set()
        self.trace_enabled = False   # 诊断开关：开启后给每笔打部件标签并记录子框
        self.trace = []

    def skeleton(self, ch, depth=0):
        if depth > 24:
            raise RecursionError(ch)
        if ch in self.comp:
            return self.comp[ch]
        if ch not in self.decomp:
            self.missing.add(ch)
            return None
        node, ratio, boxes = self.decomp[ch]
        return self._layout(node, ratio, boxes, depth)

    def _layout(self, node, ratio, boxes, depth):
        if isinstance(node, str):
            return self.skeleton(node, depth + 1)
        op, kids = node
        explicit = boxes is not None
        if explicit:
            bl = list(boxes)
        elif op == '⿰' and ratio is None and isinstance(kids[0], str):
            bl = default_boxes(op, LEFT_PCT.get(kids[0]))
        else:
            bl = default_boxes(op, ratio)
        sks = []
        for i, kid in enumerate(kids):
            if isinstance(kid, str):
                role = _role(op, i)
                key = kid
                if role and (kid + '@' + role) in self.comp:
                    key = kid + '@' + role
                sk = self.skeleton(key, depth + 1)
            else:
                sk = self._layout(kid, None, None, depth + 1)
            if sk is None:
                return None
            sks.append(sk)
        out = []
        names = [k for k in kids if isinstance(k, str)]
        # ⿲ 列宽：中间是窄件（瓜刂讠纟…）时固定占 26%，两侧平分剩余；
        # 否则按各件自然宽度分配（瓣 的辛是宽件、瓜是窄件，平均三分会把辛
        # 压窄、把窄件拉宽）。窄件用 @middle 变体，画布本就窄，1:1 落位。
        if op == '⿲' and not explicit and len(sks) == 3:
            gap = 100.0
            avail = 1000.0 - 2 * gap
            mid = kids[1] if isinstance(kids[1], str) else None
            if mid in NARROW_MIDDLE:
                mw = avail * 0.29
                sw = (avail - mw) / 2
                bl = [(0.0, 0.0, sw, 1000.0),
                      (sw + gap, 0.0, mw, 1000.0),
                      (sw + gap + mw + gap, 0.0, sw, 1000.0)]
            else:
                nat = []
                for sk in sks:
                    if not sk:
                        nat.append(1.0)
                        continue
                    b = bbox(sk)
                    nat.append(max(b[2] - b[0], 1.0))
                tot = sum(nat)
                raw = [max(200.0, min(560.0, avail * v / tot)) for v in nat]
                k = avail / sum(raw)
                x = 0.0
                bl = []
                for v in raw:
                    wv = v * k
                    bl.append((x, 0.0, wv, 1000.0))
                    x += wv + gap
        for i, (kid, sk, box) in enumerate(zip(kids, sks, bl)):
            x, y, w, h = box
            if not explicit:
                role = _role(op, i)
                if op in ENC and i == 1:
                    # 内框按内件笔画数自适应：笔多放大、笔少缩小
                    k = min(1.16, max(0.78, 0.82 + 0.045 * (len(sk) - 3)))
                    cx, cy = x + w / 2, y + h / 2
                    nw, nh = w * k, h * k
                    x, y, w, h = cx - nw / 2, cy - nh / 2, nw, nh
                elif isinstance(kid, str) and role == 'left':
                    if kid in ('口', '囗'):
                        # 左旁口取近方形，垂直略上提；否则通高会拉成竖长条
                        side = min(w, h * 0.62)
                        x = x + (w - side) / 2
                        y = y + (h - side) * 0.38
                        w, h = side, side
                    elif kid in ('日', '目'):
                        y, h = y + h * 0.05, h * 0.80
            cap = None if (isinstance(kid, str) and kid in FLAT_PARTS) else 3.0
            if isinstance(kid, str) and kid in SQUARE_PARTS:
                cap = 1.45
            # 底座件（皿血灬心儿八）作 ⿱ 下件：放宽比例并略收窄，防底座压窄发空
            if op == '⿱' and i == 1 and isinstance(kid, str) and kid in BASE_PARTS:
                cap = 2.6
                if not explicit:
                    nw = w * 0.88
                    x, w = x + (w - nw) / 2, nw
            # ⿰ 右件若是「也/己/巴/力/刀」这类横向展开的少笔字，通高会被拉成
            # 一根竖钩（地/他/她 都踩过）。宋体里它们比左旁略矮、垂直居中。
            if op == '⿰' and i == 1 and isinstance(kid, str) and kid in RIGHT_SHORT:
                nh = h * 0.90
                y, h = y + (h - nh) / 2, nh
            # ⿱ 下件横向略收：宋体上下结构的下件基本不超过字宽的 94%，
            # 满宽撑上去会让 官/合/寺/目 的横比上件鼓出一圈，整字发胖。
            if op == '⿱' and i == 1 and not explicit:
                wide = isinstance(kid, str) and (kid in BASE_PARTS or kid in
                       ('一', '二', '三', '丨', '工', '土', '王', '十', '大', '人', '八', '儿'))
                if not wide:
                    nw = w * 0.94
                    x, w = x + (w - nw) / 2, nw
            fsk = fit(sk, (x, y, w, h),
                      preserve=isinstance(kid, str) and kid in PRESERVE,
                      ratio_cap=cap)
            # 窄位中间件比两侧细一档：208 宽的框里放三条 78 宽的竖线必然粘连，
            # 宋体在瓣/辨 中也是中件偏细
            if op == '⿲' and i == 1 and isinstance(kid, str) and kid in NARROW_MIDDLE:
                fsk = [[st[0], st[1] * 0.76] + list(st[2:]) for st in fsk]
            if self.trace_enabled:
                label = kid if isinstance(kid, str) else 'expr'
                # ⿲辛瓜辛 这类同层同名部件：加序号区分，否则诊断工具会把
                # 左右两个辛的墨迹框合并成一个（瓣/辨 曾误报 880 宽 + 过挤）
                if isinstance(label, str) and names.count(kid) > 1:
                    label = '%s#%d' % (kid, i)
                for st in fsk:
                    if len(st) < 3:
                        st.append({})
                    st[2] = dict(st[2]) if isinstance(st[2], dict) else {}
                    prev = st[2].get('k')
                    st[2]['k'] = (prev + '<' + label) if prev else label
                self.trace.append({'kid': label, 'box': (x, y, w, h),
                                   'ink': bbox(fsk), 'n': len(fsk),
                                   'depth': depth, 'op': op})
            out.extend(fsk)
        return out


def full_skeleton(assembler, ch, margin=60):
    """整字骨架：内容缩放到 (margin, margin)-(1000-margin, 1000-margin)。"""
    sk = assembler.skeleton(ch)
    if sk is None:
        return None
    return fit(sk, (margin, margin, 1000 - 2 * margin, 1000 - 2 * margin), thin=False)