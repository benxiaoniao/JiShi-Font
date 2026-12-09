# -*- coding: utf-8 -*-
"""按拆字批次构建并出样张。用法: python build_batch.py batch01 [batch02 ...]"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_font import build, ROOT

names = sys.argv[1:] or ['batch01']
chars = []
for name in names:
    text = (ROOT / 'data' / 'decomp' / f'{name}.txt').read_text(encoding='utf-8')
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        ch = line.split('=')[0].strip()
        if len(ch) == 1 and ch not in chars:
            chars.append(ch)

ok, missing, mc = build(chars=chars, out_name='test.ttf')
(ROOT / 'data' / 'test_chars.txt').write_text(''.join(ok), encoding='utf-8')
print('missing glyphs:', ''.join(missing))