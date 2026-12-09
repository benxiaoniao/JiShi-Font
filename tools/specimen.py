# -*- coding: utf-8 -*-
"""从构建好的 TTF 渲染样张 PNG。用法: python specimen.py <ttf> <chars|@file> <out.png> [cols]"""
import sys, pathlib
from PIL import Image, ImageDraw, ImageFont

def main():
    ttf, chars_arg, out = sys.argv[1], sys.argv[2], sys.argv[3]
    cols = int(sys.argv[4]) if len(sys.argv) > 4 else 10
    if chars_arg.startswith('@'):
        chars = pathlib.Path(chars_arg[1:]).read_text(encoding='utf-8').strip()
    else:
        chars = chars_arg
    size = 84
    cell = 100
    rows = (len(chars) + cols - 1) // cols
    img = Image.new('RGB', (cols * cell, rows * cell), 'white')
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(ttf, size)
    for i, ch in enumerate(chars):
        r, c = divmod(i, cols)
        x0, y0 = c * cell, r * cell
        d.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], outline='#dddddd')
        d.text((x0 + cell / 2, y0 + cell / 2), ch, font=f, fill='black', anchor='mm')
    img.save(out)
    print('specimen:', out, f'{len(chars)} chars')

if __name__ == '__main__':
    main()