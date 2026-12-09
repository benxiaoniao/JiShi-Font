# -*- coding: utf-8 -*-
"""单字精修检查器：结构树 + 子框可视化 + 每部件真实落位。

解决"改比例→全量重建→看图猜"的盲修问题：
  1) 文本报告：每个部件的目标子框、部件自身墨迹包围盒、实际拉伸比、
     占据面积比、与相邻部件的最近间隙（<30 设计单位即判定为过挤）。
  2) 图片报告：字形以黑色渲染，每个部件按落位画出各自的墨迹框与编号，
     可选叠加参考字体（浅灰）做形状对照。

用法：
    python tools/inspect_char.py 啊 醇 蓝 --out dist/review/insp.png
    python tools/inspect_char.py 啊 --ref C:/Windows/Fonts/simsun.ttc
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from engine import Assembler, load_decomp, full_skeleton, bbox, ROOT, ENC   # noqa: E402
from components import COMPONENTS                                      # noqa: E402
from render import ASCENT, UPM                                         # noqa: E402
import render                                                          # noqa: E402

from PIL import Image, ImageDraw, ImageFont                            # noqa: E402


def analyse(asm, ch):
    asm.trace_enabled = True
    asm.trace = []
    raw = asm.skeleton(ch)
    tr = list(asm.trace)
    asm.trace = []
    if raw is None:
        asm.trace_enabled = False
        return None, [], None
    full = full_skeleton(asm, ch)      # 保持开启，标签随 meta 传下去
    asm.trace_enabled = False
    asm.trace = []
    if full is None:
        return None, tr, None
    rb = bbox(raw)
    fb = bbox(full)
    sx = (fb[2] - fb[0]) / max(rb[2] - rb[0], 1e-6)
    sy = (fb[3] - fb[1]) / max(rb[3] - rb[1], 1e-6)
    return full, tr, {'raw': rb, 'full': fb, 'sx': sx, 'sy': sy}


def leaf_boxes(sk):
    """按部件标签聚合最终笔画的墨迹框。"""
    groups = {}
    for st in sk:
        key = st[2].get('k', '?') if len(st) > 2 and isinstance(st[2], dict) else '?'
        groups.setdefault(key, []).append(st)
    out = []
    for key, sts in groups.items():
        b = bbox(sts)
        out.append((key, b, len(sts)))
    out.sort(key=lambda t: (t[1][1], t[1][0]))
    return out


def gap_report(boxes, op_of=None, thr=25):
    """部件墨迹框明显重叠（叠掉较小者 25% 以上）才算过挤；相接不算。
    包围类（门/囗/匚…）外框墨迹天然包住内件，与内件的重叠不算缺陷。"""
    op_of = op_of or {}
    rows = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            ka = boxes[i][0].split('<')[0]
            kb = boxes[j][0].split('<')[0]
            if op_of.get(ka) in ENC or op_of.get(kb) in ENC:
                continue
            a = boxes[i][1]
            b = boxes[j][1]
            ox = min(a[2], b[2]) - max(a[0], b[0])
            oy = min(a[3], b[3]) - max(a[1], b[1])
            if ox <= 0 or oy <= 0:
                continue
            amin = min((a[2] - a[0]) * (a[3] - a[1]),
                       (b[2] - b[0]) * (b[3] - b[1])) or 1.0
            pct = 100.0 * ox * oy / amin
            if pct >= thr:
                rows.append((boxes[i][0], boxes[j][0], round(pct)))
    return rows


def draw(chars, font_path, out_path, ref_path=None, cell=380, cols=4):
    rows = (len(chars) + cols - 1) // cols
    W, H = cols * cell, rows * (cell + 26)
    img = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(img)
    try:
        fb = ImageFont.truetype(r'C:/Windows/Fonts/msyh.ttc', 15)
    except Exception:
        fb = ImageFont.load_default()

    for idx, ch in enumerate(chars):
        cx = (idx % cols) * cell
        cy = (idx // cols) * (cell + 26)
        box_area = (cx, cy, cx + cell, cy + cell)
        d.rectangle(box_area, outline=(228, 228, 228))
        d.text((cx + 6, cy + cell + 4), ch, fill=(90, 90, 90), font=fb)

        s = int(cell * 0.86)
        ox = cx + (cell - s) // 2
        oy = cy + (cell - s) // 2

        if ref_path:
            fr = ImageFont.truetype(ref_path, s)
            d.text((ox, oy), ch, font=fr, fill=(228, 228, 228))
        f = ImageFont.truetype(font_path, s)
        d.text((ox, oy), ch, font=f, fill=(0, 0, 0))
    img.save(out_path)
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('chars')
    ap.add_argument('--out', default=r'dist\review\inspect.png')
    ap.add_argument('--ref', default=None)
    ap.add_argument('--cell', type=int, default=380)
    ap.add_argument('--cols', type=int, default=4)
    ap.add_argument('--ttf', default=r'dist\ZiXingKe-Regular.ttf')
    a = ap.parse_args()

    asm = Assembler(COMPONENTS, load_decomp())
    chars = list(a.chars)

    for ch in chars:
        full, tr, tf = analyse(asm, ch)
        print('=' * 60)
        if full is None:
            print(ch, '无骨架')
            continue
        print('%s  笔画 %d  整字框 x[%.0f,%.0f] y[%.0f,%.0f]  全字缩放 sx=%.2f sy=%.2f'
              % (ch, len(full), tf['full'][0], tf['full'][2], tf['full'][1], tf['full'][3],
                 tf['sx'], tf['sy']))
        lbs = leaf_boxes(full)
        total = sum((b[2] - b[0]) * (b[3] - b[1]) for _, b, _ in lbs) or 1.0
        for key, b, n in lbs:
            w = b[2] - b[0]
            h = b[3] - b[1]
            print('   %-10s 笔%2d  x[%4.0f,%4.0f] y[%4.0f,%4.0f]  %4.0f×%4.0f  面积%4.1f%%'
                  % (key, n, b[0], b[2], b[1], b[3], w, h,
                     100.0 * w * h / total))
        if tr:
            print('   —— 子框 vs 墨迹落位（同一父坐标系，直接可比）——')
            for r in tr:
                bx = r['box']
                ib = r.get('ink') or (0, 0, 0, 0)
                iw, ih = ib[2] - ib[0], ib[3] - ib[1]
                fw = 100.0 * iw / max(bx[2], 1e-6)
                fh = 100.0 * ih / max(bx[3], 1e-6)
                # 单横/单竖部件在一维上天然为 0，不参与该维判定
                flat = iw < 20
                tall = ih < 20
                flag = ''
                if (fw > 112 and not flat) or (fh > 112 and not tall):
                    flag = ' 溢出'
                elif (fw < 70 and not flat) or (fh < 70 and not tall):
                    flag = ' 未填满'
                print('     %-8s 框%3.0f×%3.0f 墨%3.0f×%3.0f 填充%3.0f%%×%3.0f%% 笔%2d%s'
                      % (r['kid'], bx[2], bx[3], iw, ih, fw, fh, r['n'], flag))
        # 叶子标签是完整路径（门<阑），trace 里存的是部件名，按根名对齐
        op_of = {r['kid'].split('<')[0]: r['op'] for r in tr}
        g = gap_report(lbs, op_of)
        if g:
            print('   过挤：' + '；'.join('%s-%s 叠%.0f%%' % t for t in g[:8]))
        blanks = [(k, b) for k, b, _ in lbs
                  if ((b[2] - b[0]) < 120 and (b[3] - b[1]) < 20)
                  or ((b[3] - b[1]) < 120 and (b[2] - b[0]) < 20)
                  or ((b[2] - b[0]) < 120 and (b[3] - b[1]) < 120)]
        if blanks:
            print('   偏小：' + '、'.join(k for k, _ in blanks))

    draw(a.chars, str(ROOT / a.ttf), str(ROOT / a.out), a.ref, a.cell, a.cols)
    print('preview ->', a.out)


if __name__ == '__main__':
    main()
