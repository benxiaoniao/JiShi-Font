# -*- coding: utf-8 -*-
"""试拼装：只构建 batch00 中出现的字，出样张。"""
import sys, pathlib, re
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_font import build, ROOT

text = (ROOT / 'data' / 'decomp' / 'batch00_test.txt').read_text(encoding='utf-8')
chars = []
for line in text.splitlines():
    line = line.strip()
    if not line or line.startswith('#'):
        continue
    ch = line.split('=')[0].strip()
    if len(ch) == 1 and ch not in chars:
        chars.append(ch)

ok, missing, mc = build(chars=chars, out_name='test.ttf')
(ROOT / 'data' / 'test_chars.txt').write_text(''.join(ok), encoding='utf-8')
print('ok:', ''.join(ok))
print('missing glyphs:', ''.join(missing))