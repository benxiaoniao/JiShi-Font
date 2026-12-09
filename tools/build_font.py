# -*- coding: utf-8 -*-
"""构建 TTF：字形项目自研字体（几何黑体）。"""
import json, pathlib, sys
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from engine import Assembler, load_decomp, full_skeleton, ROOT
from components import COMPONENTS
from render import skeleton_to_glyph, UPM, ASCENT, DESCENT

FONT_FAMILY = 'ZiXing Ke'
FONT_CN = '字形刻体'
VERSION = '1.1'
AUTHOR = '陈柏林'

def build(chars=None, out_name='ZiXingKe-Regular.ttf', verbose=True):
    charset = chars or json.loads((ROOT / 'data' / 'charset.json').read_text(encoding='utf-8'))
    decomp = load_decomp()
    asm = Assembler(COMPONENTS, decomp)

    glyphs = {}
    ok, missing = [], []
    pen = TTGlyphPen(None)
    glyphs['.notdef'] = pen.glyph()
    glyphs['space'] = pen.glyph()
    cmap = {0x20: 'space'}
    metrics = {'.notdef': (UPM, 0), 'space': (UPM, 0)}

    for ch in charset:
        sk = full_skeleton(asm, ch)
        name = 'uni%04X' % ord(ch)
        if sk is None:
            missing.append(ch)
            continue
        glyphs[name] = skeleton_to_glyph(sk)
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
        'description': '100% 自研部件与拆字数据生成的刻体（仿古籍刻本）。',
        'manufacturer': AUTHOR,
        'designer': AUTHOR,
        'licenseDescription': 'CC0 1.0 Universal (Public Domain Dedication)',
    })
    # 中文名
    nt = fb.font['name']
    for nid, val in [(1, FONT_CN), (4, FONT_CN), (16, FONT_CN)]:
        nt.setName(val, nid, 3, 1, 0x804)
    fb.setupOS2(sTypoAscender=ASCENT, sTypoDescender=DESCENT, usWinAscent=ASCENT,
              usWinDescent=-DESCENT, fsType=0)
    fb.setupPost()
    fb.setupHead(unitsPerEm=UPM)
    out = ROOT / 'dist' / out_name
    fb.save(out)
    if verbose:
        print(f'built {out.name}: {len(ok)}/{len(charset)} glyphs, missing {len(missing)}')
        if asm.missing:
            ms = ''.join(sorted(asm.missing))
            print('missing components/decomp (%d): %s' % (len(asm.missing), ms))
            (ROOT / 'data' / 'missing.txt').write_text(ms, encoding='utf-8')
    return ok, missing, asm.missing

if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--charset', default=None, help='字符集 json 路径（默认 data/charset.json）')
    ap.add_argument('--out', default='ZiXingKe-Regular.ttf', help='输出文件名（dist/ 下）')
    a = ap.parse_args()
    if a.charset:
        chars = json.loads(pathlib.Path(a.charset).read_text(encoding='utf-8'))
        build(chars, out_name=a.out)
    else:
        build(out_name=a.out)