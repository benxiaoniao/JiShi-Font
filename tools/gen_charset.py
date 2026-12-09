# -*- coding: utf-8 -*-
"""生成 GB2312 全集 6763 汉字字表（不含符号区）。"""
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

def gb2312_hanzi():
    chars = []
    for hi in range(0xB0, 0xF8):        # 16-87 区为汉字区
        for lo in range(0xA1, 0xFF):
            b = bytes([hi, lo])
            try:
                ch = b.decode('gb2312')
            except UnicodeDecodeError:
                continue
            chars.append(ch)
    return chars

if __name__ == '__main__':
    chars = gb2312_hanzi()
    assert len(chars) == 6763, len(chars)
    out = ROOT / 'data' / 'charset.json'
    out.write_text(json.dumps(chars, ensure_ascii=False), encoding='utf-8')
    print('charset:', len(chars), '->', out)