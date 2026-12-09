# -*- coding: utf-8 -*-
"""拆字表静态检查（提交前必跑）：
1) 每行 IDS 语法（操作符 arity、{} 键、比例数字）
2) GB2312 覆盖率
3) 叶子引用完整性（引用的部件/字必须已定义）
用法: python check_decomp.py   （全部通过输出 RESULT: PASS）
"""
import json, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from components import COMPONENTS
from engine import parse_expr, ROOT

def walk(node, refs):
    if isinstance(node, str):
        refs.add(node)
    else:
        for k in node[1]:
            walk(k, refs)

def main():
    errors, defined, refs = [], set(), set()
    for f in sorted((ROOT / 'data' / 'decomp').glob('*.txt')):
        for ln, line in enumerate(f.read_text(encoding='utf-8').splitlines(), 1):
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            ch, expr = line.split('=', 1)
            defined.add(ch)
            parts = re.sub(r'@\[[^\]]+\]', ' ', expr).split()
            try:
                node, rest = parse_expr(parts[0])
                if rest.strip():
                    errors.append(f'{f.name}:{ln} {ch}: trailing {rest!r}')
                if len(parts) > 1:
                    float(parts[1])
                walk(node, refs)
            except Exception as ex:
                errors.append(f'{f.name}:{ln} {ch}: {ex}')
    charset = json.loads((ROOT / 'data' / 'charset.json').read_text(encoding='utf-8'))
    known = set(COMPONENTS) | defined
    uncovered = [c for c in charset if c not in known]
    dangling = sorted(refs - known)
    print('syntax errors:', len(errors))
    for e in errors[:30]:
        print('  ', e)
    print('charset uncovered:', len(uncovered), ''.join(uncovered[:60]))
    print('dangling refs:', len(dangling), ''.join(dangling[:60]))
    ok = not errors and not uncovered and not dangling
    print('RESULT:', 'PASS' if ok else 'FAIL')
    sys.exit(0 if ok else 1)

if __name__ == '__main__':
    main()