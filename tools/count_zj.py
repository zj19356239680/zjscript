"""Count physical and effective ZJ lines without counting bracket-only padding."""
import argparse
import json
import sys
from pathlib import Path


def count(path):
    lines = path.read_text(encoding='utf-8-sig').splitlines()
    blank = comments = brackets = code = 0
    for line in lines:
        stripped = line.strip()
        if not stripped:
            blank += 1
        elif stripped.startswith('#'):
            comments += 1
        else:
            # Find comments outside strings, respecting JSON backslash escapes.
            quoted = escaped = False
            content = []
            for char in line:
                if not quoted and char == '#':
                    break
                content.append(char)
                if escaped:
                    escaped = False
                elif quoted and char == '\\':
                    escaped = True
                elif char == '"':
                    quoted = not quoted
            if set(''.join(content).strip()) <= set('[] \t'):
                brackets += 1
            else:
                code += 1
    return {'path': str(path), 'physical': len(lines), 'blank': blank,
            'comment_only': comments, 'bracket_only': brackets, 'effective': code,
            'nonblank_noncomment': code + brackets}


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path, nargs='?', default=Path(__file__).resolve().parents[1]/'apps/task_manager.zj')
    args = parser.parse_args()
    result = count(args.path)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['effective'] >= 200 else 1)
