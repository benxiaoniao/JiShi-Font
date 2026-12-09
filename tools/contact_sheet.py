# -*- coding: utf-8 -*-
"""对照样张工具（P0 评测基建）。

任意字集 -> 网格样张，支持三种模式：
  grid  默认。本项目字形大格渲染，可选角标（参考字体小字，标注"应是什么字"）。
  pair  --ref 指定参考字体后，每格上下双行对照：上=本项目，下=参考字体。
  ref   仅渲染参考字体（调试用）。

参考字体仅用于目视评审对照，其轮廓/骨架数据不得进入本项目（数据纯度红线）。

用法:
  python contact_sheet.py <ttf> <chars|@file|level1|level2|all> <out.png>
                          [--cols N] [--cell N] [--ref 参考字体路径]
                          [--label] [--split N] [--mode grid|pair|ref]

  chars  直接字符串；@file 读文件；level1/level2/all 取 charset.json
         （GB2312 区位序，前 3755 为一级）。
  --split N  每 N 字自动分页，输出 out_001.png / out_002.png ...
  --label    角标参考小字（需 --ref 提供字体；仅目视辅助）。

示例（一级字表首轮评审，500 字/批、每批 2 页）:
  python contact_sheet.py dist/ZiXingSans-Regular.ttf level1 dist/review/l1.png \
      --cols 16 --cell 110 --ref C:/Windows/Fonts/simhei.ttf --label --split 250
"""
import argparse, json, pathlib, sys

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_chars(arg):
    if arg == 'level1':
        return ''.join(json.loads((ROOT / 'data' / 'charset.json').read_text(encoding='utf-8'))[:3755])
    if arg == 'level2':
        return ''.join(json.loads((ROOT / 'data' / 'charset.json').read_text(encoding='utf-8'))[3755:])
    if arg == 'all':
        return ''.join(json.loads((ROOT / 'data' / 'charset.json').read_text(encoding='utf-8')))
    if arg.startswith('@'):
        return pathlib.Path(arg[1:]).read_text(encoding='utf-8').strip()
    return arg


def render_sheet(chars, ttf, out, cols, cell, ref=None, label=False, mode='grid', title=''):
    rows = (len(chars) + cols - 1) // cols
    head_h = 36
    # pair 模式：每格上部本项目（cell 高），下部参考（ref_h 高）
    ref_h = int(cell * 0.62) if mode == 'pair' else 0
    cell_h = cell + ref_h
    W, H = cols * cell, rows * cell_h + head_h
    img = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(img)

    f_main = ImageFont.truetype(ttf, int(cell * 0.74))
    f_ref = ImageFont.truetype(ref, int((ref_h if mode == 'pair' else cell) * 0.72)) if (ref and mode in ('pair', 'ref')) else None
    f_label = ImageFont.truetype(ref, max(14, int(cell * 0.18))) if (ref and label) else None
    f_head = ImageFont.truetype(ref, 20) if ref else ImageFont.load_default()

    d.text((8, 8), title, font=f_head, fill='#666666')
    for i, ch in enumerate(chars):
        r, c = divmod(i, cols)
        x0, y0 = c * cell, r * cell_h + head_h
        d.rectangle([x0, y0, x0 + cell - 1, y0 + cell_h - 1], outline='#dddddd')
        if mode == 'pair':
            d.line([x0, y0 + cell, x0 + cell, y0 + cell], fill='#eeeeee')
            d.text((x0 + cell / 2, y0 + cell / 2), ch, font=f_main, fill='black', anchor='mm')
            d.text((x0 + cell / 2, y0 + cell + ref_h / 2), ch, font=f_ref, fill='#888888', anchor='mm')
        elif mode == 'ref':
            d.text((x0 + cell / 2, y0 + cell / 2), ch, font=f_ref, fill='black', anchor='mm')
        else:
            d.text((x0 + cell / 2, y0 + cell / 2), ch, font=f_main, fill='black', anchor='mm')
        if f_label is not None:
            d.text((x0 + 4, y0 + 3), ch, font=f_label, fill='#bbbbbb')
    img.save(out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ttf')
    ap.add_argument('chars')
    ap.add_argument('out')
    ap.add_argument('--cols', type=int, default=16)
    ap.add_argument('--cell', type=int, default=110)
    ap.add_argument('--ref', default=None, help='参考字体路径（仅目视对照，数据不得入库）')
    ap.add_argument('--label', action='store_true', help='角标参考小字（需 --ref）')
    ap.add_argument('--split', type=int, default=0, help='每页字数，0=不分页')
    ap.add_argument('--mode', choices=['grid', 'pair', 'ref'], default=None)
    args = ap.parse_args()

    mode = args.mode or ('pair' if args.ref and not args.label else 'grid')
    if mode in ('pair', 'ref') and not args.ref:
        sys.exit('pair/ref 模式需要 --ref 参考字体')
    if args.label and not args.ref:
        sys.exit('--label 需要 --ref 提供参考字体')

    chars = load_chars(args.chars)
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    pages = []
    if args.split and args.split > 0:
        chunks = [chars[i:i + args.split] for i in range(0, len(chars), args.split)]
        for k, chunk in enumerate(chunks, 1):
            p = out.with_name(f'{out.stem}_{k:03d}.png')
            title = f'{pathlib.Path(args.ttf).name}  {args.chars}  chars {(k-1)*args.split+1}-{(k-1)*args.split+len(chunk)}  [{mode}]'
            render_sheet(chunk, args.ttf, p, args.cols, args.cell, args.ref, args.label, mode, title)
            pages.append(p)
    else:
        title = f'{pathlib.Path(args.ttf).name}  {len(chars)} chars  [{mode}]'
        render_sheet(chars, args.ttf, out, args.cols, args.cell, args.ref, args.label, mode, title)
        pages.append(out)
    for p in pages:
        print('contact sheet:', p)
    print('total:', len(chars), 'chars,', len(pages), 'sheet(s)')


if __name__ == '__main__':
    main()