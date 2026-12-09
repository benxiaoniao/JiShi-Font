# -*- coding: utf-8 -*-
"""部件变形榜单 —— 找出落位时被拉伸变形最狠的高频部件，排 @role 变体的优先级。

背景：fit 是按目标子框把部件墨迹**非等比**拉到框里，部件自身的宽高比
一旦和目标框差得远，笔画就被压扁/拉长（蓝 的 日、草 的 日 都吃过这个亏）。
补 @role 变体（按目标框比例重画笔布）是唯一不伤布局的解法，但部件有 450 多个，
靠人猜优先级不现实，故用这个工具量化。

指标：
    deform = max(r_ink / r_sk, r_sk / r_ink)
    r_sk   部件骨架自身的宽高比；r_ink 落位后的宽高比
    deform = 1 表示没变形，2 表示一维被拉成另一维的两倍。

排序分：count * (deform - 1)，即「引用次数 × 变形程度」。

用法：
    python tools/suggest_variants.py                 # 默认 top 40，最小 deform 1.7
    python tools/suggest_variants.py --top 80 --min-deform 2.0
输出：data/variants.tsv
"""
import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

from engine import Assembler, load_decomp, bbox      # noqa: E402
from components import COMPONENTS                    # noqa: E402


def guess_role(box):
    """按子框中心相对整字中心的位置粗判角色，仅用于聚类展示。"""
    cx = box[0] + box[2] / 2
    cy = box[1] + box[3] / 2
    if box[2] < 420 and cx < 460:
        return 'left'
    if box[2] < 420 and cx > 540:
        return 'right'
    if box[3] < 420 and cy < 460:
        return 'top'
    if box[3] < 420 and cy > 540:
        return 'bottom'
    return 'full'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--top', type=int, default=40)
    ap.add_argument('--min-deform', type=float, default=1.7)
    ap.add_argument('--limit', type=int, default=0, help='只扫前 N 个字（调试用）')
    args = ap.parse_args()

    chars = json.loads((ROOT / 'data' / 'charset.json').read_text(encoding='utf-8'))
    if args.limit:
        chars = chars[:args.limit]
    asm = Assembler(COMPONENTS, load_decomp())

    # (label, role) -> [次数, deform 累加, 最大 deform, 代表字, 骨架比例]
    stats = collections.defaultdict(lambda: [0, 0.0, 0.0, '', 0.0])
    seen_variant = set()
    for ch in chars:
        asm.trace = []
        asm.trace_enabled = True
        try:
            asm.skeleton(ch)
        except Exception:
            continue
        tr = list(asm.trace)
        asm.trace = []
        asm.trace_enabled = False
        for rec in tr:
            label = rec['kid'].split('<')[0]
            if label not in COMPONENTS:
                continue            # 表达式节点（监、早 这类）不是真部件
            ink = rec['ink']
            iw, ih = ink[2] - ink[0], ink[3] - ink[1]
            if iw <= 1 or ih <= 1:
                continue
            skb = bbox(COMPONENTS[label])
            sw, sh = skb[2] - skb[0], skb[3] - skb[1]
            if sw <= 1 or sh <= 1:
                continue
            r_sk, r_ink = sw / sh, iw / ih
            deform = max(r_ink / r_sk, r_sk / r_ink)
            key = (label, guess_role(rec['box']))
            s = stats[key]
            s[0] += 1
            s[1] += deform
            if deform > s[2]:
                s[2], s[3] = deform, ch
            s[4] = round(r_sk, 2)

    rows = []
    for (label, role), (n, tot, worst, ch, r_sk) in stats.items():
        avg = tot / n
        if avg < args.min_deform:
            continue
        rows.append((n * (avg - 1), label, role, round(avg, 2), round(worst, 2),
                     n, r_sk, ch, ('@' + role) in ''.join(COMPONENTS.keys())))
    rows.sort(reverse=True)

    out = ROOT / 'data' / 'variants.tsv'
    with out.open('w', encoding='utf-8', newline='') as f:
        f.write('score\tpart\trole\tavg_deform\tworst_deform\tcount\tsk_ratio\tworst_char\thas_variant\n')
        for r in rows:
            f.write('%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' %
                    (round(r[0], 1), r[1], r[2], r[3], r[4], r[5], r[6], r[7], 'Y' if r[8] else ''))
    print('扫描 %d 字，命中 %d 组（deform>=%.1f），已写 %s'
          % (len(chars), len(rows), args.min_deform, out))
    print('score\tpart\trole\tdeform\tcount\tsk_ratio\tworst\t样例字')
    for r in rows[:args.top]:
        print('%.1f\t%s\t%s\t%.2f\t%d\t%.2f\t%.2f\t%s'
              % (r[0], r[1], r[2], r[3], r[5], r[6], r[4], r[7]))


if __name__ == '__main__':
    main()
