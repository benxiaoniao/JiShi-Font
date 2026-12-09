# -*- coding: utf-8 -*-
"""全表体检：按缺陷严重度给每个字打分并排序，产出 data/audit.tsv。

指标：
  density   整字墨迹密度（低＝笔画偏少/偏散）
  min_gap   部件间最近间隙（<25 视为过挤，部件会粘连）
  small     过小部件数（宽或高 <90，且不止一笔）
  score     综合分，越高越该先修

用法：
    python tools/audit_font.py                # 全表体检，打印 Top 30
    python tools/audit_font.py --top 100      # 调整打印条数
    python tools/audit_font.py --chars 啊醇蓝  # 只查指定字
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from engine import Assembler, load_decomp, full_skeleton, bbox, ROOT, ENC   # noqa: E402
from components import COMPONENTS                                      # noqa: E402
import render                                                          # noqa: E402
from inspect_char import leaf_boxes, gap_report                         # noqa: E402


def audit_one(asm, ch):
    asm.trace_enabled = True
    asm.trace = []
    raw = asm.skeleton(ch)
    tr = list(asm.trace)
    if raw is None:
        asm.trace_enabled = False
        return None
    full = full_skeleton(asm, ch)
    asm.trace_enabled = False
    if full is None:
        return None
    samples = []
    for st in full:
        samples += render._centerline(st)
    dens = render._density(samples, render.KE_BW)
    parts = leaf_boxes(full)
    gaps = gap_report(parts)
    # 包围类（⿸⿹⿺…）的外框 bbox 几乎覆盖整字，与内件必然重叠，不算过挤
    enclosed = any(r['op'] in ENC for r in tr)
    if enclosed:
        gaps = []
    mingap = min([g[2] for g in gaps], default=999)
    small = sum(1 for k, b, n in parts
                if n >= 2 and ((b[2] - b[0]) < 90 or (b[3] - b[1]) < 90))
    n_overlap = len(gaps)
    score = 0.0
    score += n_overlap * 3.0
    score += small * 2.0
    if len(full) >= 6:          # 单笔/少笔字密度天然低，不惩罚
        score += max(0.0, 0.55 - dens) * 30.0
    return {'char': ch, 'density': round(dens, 3), 'mingap': round(mingap, 1),
            'small': small, 'tight': n_overlap, 'score': round(score, 2),
            'parts': len(parts), 'strokes': len(full)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--chars', default=None)
    ap.add_argument('--top', type=int, default=30)
    a = ap.parse_args()

    if a.chars:
        chars = list(a.chars)
    else:
        chars = json.loads((ROOT / 'data' / 'charset.json').read_text(encoding='utf-8'))

    asm = Assembler(COMPONENTS, load_decomp())
    rows = []
    for ch in chars:
        r = audit_one(asm, ch)
        if r:
            rows.append(r)
    rows.sort(key=lambda r: -r['score'])

    print('体检 %d 字，有缺陷(score>0) %d 字' % (len(rows), sum(1 for r in rows if r['score'] > 0)))
    print('%-4s %6s %6s %6s %6s %6s %5s' % ('字', '分数', '密度', '间隙', '过挤', '小件', '笔画'))
    for r in rows[:a.top]:
        print('%-4s %6.1f %6.2f %6.0f %6d %6d %5d'
              % (r['char'], r['score'], r['density'], r['mingap'],
                 r['tight'], r['small'], r['strokes']))

    out = ROOT / 'data' / 'audit.tsv'
    with open(out, 'w', encoding='utf-8') as f:
        f.write('char\tscore\tdensity\tmingap\ttight\tsmall\tparts\tstrokes\n')
        for r in rows:
            f.write('%s\t%.2f\t%.3f\t%.1f\t%d\t%d\t%d\t%d\n'
                    % (r['char'], r['score'], r['density'], r['mingap'],
                       r['tight'], r['small'], r['parts'], r['strokes']))
    print('written', out)


if __name__ == '__main__':
    main()
