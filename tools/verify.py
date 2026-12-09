# -*- coding: utf-8 -*-
"""全量校验：cmap 覆盖、字形包围盒越界、空字形检查。"""
import json, pathlib, sys
from fontTools.ttLib import TTFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
font = TTFont(ROOT / 'dist' / 'ZiXingKe-Regular.ttf')
charset = json.loads((ROOT / 'data' / 'charset.json').read_text(encoding='utf-8'))
cmap = font.getBestCmap()
glyf = font['glyf']

missing = [c for c in charset if ord(c) not in cmap]
empty, out_of_bounds = [], []
for ch in charset:
    name = cmap.get(ord(ch))
    if not name:
        continue
    g = glyf[name]
    if g.numberOfContours == 0:
        empty.append(ch)
        continue
    if (g.xMin < 0 or g.xMax > 1000 or g.yMin < -120 or g.yMax > 880):
        out_of_bounds.append((ch, g.xMin, g.yMin, g.xMax, g.yMax))

print('charset:', len(charset))
print('cmap missing:', len(missing), ''.join(missing[:50]))
print('empty glyphs:', len(empty), ''.join(empty[:50]))
print('out of bounds:', len(out_of_bounds))
for t in out_of_bounds[:20]:
    print('  ', t)
print('RESULT:', 'PASS' if not missing and not empty and not out_of_bounds else 'CHECK')