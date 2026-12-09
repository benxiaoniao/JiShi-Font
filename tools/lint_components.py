# -*- coding: utf-8 -*-
"""部件骨架体检 —— 专门抓"画法错"，不是"比例错"。

为什么需要它：字形看起来别扭，很多次根因不在 fit/布局，而在部件骨架本身
画错了。已踩过的两类：

1) **横用折线画**：`P((x0,y),(x1,y))` 的笔宽是 1.0（竖的粗），而 `H()` 横笔
   只有 0.56 倍。皿 的上横原来就是折线首段 → 横粗如竖、底横反而细，
   整字像"四根短竖挂在一条横上"。
2) **封闭小方框**：臣 的中间原来用四段折线画成一个闭合方框，实际字形是
   "两横 + 右侧短竖"，封口后看着像"巨/口"。

用法：
    python tools/lint_components.py            # 只列问题
    python tools/lint_components.py --top 40   # 按引用次数排序，取前 40
"""
import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from components import COMPONENTS                      # noqa: E402
from engine import stroke_meta, _has_diagonal          # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent


def usage_count():
    """粗估每个部件键被多少条拆字条目引用（用于排优先级）。"""
    txt = []
    for f in sorted((ROOT / 'data' / 'decomp').glob('*.txt')):
        for line in f.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                txt.append(line.split('=', 1)[1])
    blob = '\n'.join(txt)
    cnt = {}
    for k in COMPONENTS:
        base = k.split('@')[0]
        if len(base) > 1:
            n = blob.count('{' + base + '}')
        else:
            n = len(re.findall(re.escape(base), blob))
        cnt[k] = n
    return cnt


def h_problems(strokes):
    """找"一笔里横竖混合"的笔画。

    单独一条水平线用 P 画是无害的：v3 渲染会按中轴方向判成 'h'，取 KE_H(0.56)。
    真正的错误是一笔画了「上横→右竖→下横」这种折线（口 原来的写法），整笔只能
    判成 other，横竖同宽 —— 这才让整字退回黑体观感。
    """
    out = []
    for idx, st in enumerate(strokes):
        pts = st[0]
        if stroke_meta(st).get('curve') or len(pts) < 3:
            continue
        has_h = has_v = False
        for a, b in zip(pts, pts[1:]):
            dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
            if dx > 150 and dy <= 0.10 * dx:
                has_h = True
            elif dy > 150 and dx <= 0.10 * dy:
                has_v = True
        if has_h and has_v:
            out.append((idx, '一笔内横竖混合（整笔判 other，横会被画成竖那么粗）'))
    return out


def closed_box(strokes):
    """折线四段首尾相接 → 闭合小方框，多为画出多余的封口。"""
    for idx, st in enumerate(strokes):
        pts = st[0]
        if stroke_meta(st).get('curve') or len(pts) != 5:
            continue
        if abs(pts[0][0] - pts[-1][0]) < 25 and abs(pts[0][1] - pts[-1][1]) < 25:
            return idx
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--top', type=int, default=0)
    a = ap.parse_args()
    cnt = usage_count()
    rows = []
    for key, strokes in COMPONENTS.items():
        probs = h_problems(strokes)
        box = closed_box(strokes)
        if not probs and box is None:
            continue
        rows.append((key, cnt.get(key, 0), probs, box))
    rows.sort(key=lambda r: -r[1])
    if a.top:
        rows = rows[:a.top]
    total = sum(1 for k, s in COMPONENTS.items() if h_problems(s) or closed_box(s))
    print('部件 %d 个，画法可疑 %d 个（下列按引用次数排序）\n' % (len(COMPONENTS), total))
    for key, n, probs, box in rows:
        head = '%-10s 引用%4d' % (key, n)
        if box is not None:
            print(head + '  闭合方框（第 %d 笔）' % box)
        for idx, msg in probs:
            print(head + '  第%d笔 %s' % (idx, msg))
    print('\n共 %d 个部件命中。修的时候优先改引用次数高的。' % len(rows))


if __name__ == '__main__':
    main()
