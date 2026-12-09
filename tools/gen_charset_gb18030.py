# -*- coding: utf-8 -*-
"""GB 18030-2022 覆盖面盘点：按实现级别统计可编码字符，并对照本项目的
拆字表/部件覆盖，输出缺口报告。只统计、不改数据。

用法：
    python tools/gen_charset_gb18030.py            # 打印统计 + 缺口摘要
    python tools/gen_charset_gb18030.py --level 2  # 导出级别 2 字表
    python tools/gen_charset_gb18030.py --write    # 写 data/charset_gb18030_l{1,2,3}.json
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from engine import load_decomp, ROOT          # noqa: E402
from components import COMPONENTS             # noqa: E402

# GB18030-2022 汉字相关区段（含 2022 版新增的扩展 G/H）
RANGES = [
    ('基本区 CJK', 0x4E00, 0x9FFF),
    ('扩展A', 0x3400, 0x4DBF),
    ('扩展B', 0x20000, 0x2A6DF),
    ('扩展C', 0x2A700, 0x2B73F),
    ('扩展D', 0x2B740, 0x2B81F),
    ('扩展E', 0x2B820, 0x2CEAF),
    ('扩展F', 0x2CEB0, 0x2EBEF),
    ('扩展G', 0x30000, 0x3134F),
    ('扩展H', 0x31350, 0x323AF),
    ('兼容汉字', 0xF900, 0xFAFF),
    ('部首', 0x2E80, 0x2EFF),
    ('康熙部首', 0x2F00, 0x2FDF),
    ('CJK笔画', 0x31C0, 0x31EF),
    ('注音/符号', 0x3000, 0x303F),
    ('全角形式', 0xFF00, 0xFFEF),
]


def encodable(cp):
    try:
        chr(cp).encode('gb18030')
        return True
    except UnicodeEncodeError:
        return False


def scan():
    out = {}
    for name, lo, hi in RANGES:
        chars = [chr(cp) for cp in range(lo, hi + 1) if encodable(cp)]
        out[name] = chars
    return out


def cover(ch, decomp, comp):
    return ch in decomp or ch in comp


def main():
    groups = scan()
    total = sum(len(v) for v in groups.values())
    print('GB18030 可编码字符（按区段）：')
    for name, chars in groups.items():
        print('  %-10s %6d' % (name, len(chars)))
    print('  %-10s %6d' % ('合计', total))

    basic = groups['基本区 CJK']
    ext_a = groups['扩展A']
    level1 = set(basic) | set(groups['注音/符号']) | set(groups['全角形式'])
    level2 = level1 | set(ext_a) | set(groups['兼容汉字'])
    level3 = set().union(*[set(v) for v in groups.values()])

    decomp = load_decomp()
    comp = COMPONENTS
    for lv, s in (('实现级别 1', level1), ('实现级别 2', level2), ('实现级别 3', level3)):
        ok = sum(1 for ch in s if cover(ch, decomp, comp))
        print('%-10s 需字形 %6d，现有拆字/部件可覆盖 %5d，缺口 %6d'
              % (lv, len(s), ok, len(s) - ok))

    cur = json.loads((ROOT / 'data' / 'charset.json').read_text(encoding='utf-8'))
    print('当前 charset.json：%d 字，其中级别1 之外 %d 字'
          % (len(cur), sum(1 for c in cur if c not in level1)))

    if '--write' in sys.argv:
        for lv, s in ((1, level1), (2, level2), (3, level3)):
            p = ROOT / 'data' / ('charset_gb18030_l%d.json' % lv)
            p.write_text(json.dumps(sorted(s), ensure_ascii=False), encoding='utf-8')
            print('written', p.name, len(s))

    if '--level' in sys.argv:
        lv = int(sys.argv[sys.argv.index('--level') + 1])
        s = {1: level1, 2: level2, 3: level3}[lv]
        gap = [ch for ch in sorted(s) if not cover(ch, decomp, comp)]
        p = ROOT / 'data' / ('gb18030_l%d_gap.txt' % lv)
        p.write_text(''.join(gap), encoding='utf-8')
        print('gap list l%d: %d 字 -> %s' % (lv, len(gap), p.name))


if __name__ == '__main__':
    main()
