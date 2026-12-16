"""Fifth-phase migration checks.

Usage:  python check-05-references.py [--legacy]
  (no args)  report gate-covered files' links into legacy archive dirs, archive log sections, counts
  --legacy   additionally list every legacy dir that still exists with its file count
"""

import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[3]
FEATURES = ROOT / '.agents' / 'features'
ARCHIVE = FEATURES / 'archive'
STATES = ('completed', 'abandoned', 'paused')
SECTIONS = ('## 当前状态', '## 当前需求', '## 方案与决策', '## 验收场景', '## 影响文件', '## 关键变化')


def legacy_dirs():
    return sorted(p for p in ARCHIVE.iterdir() if p.is_dir() and p.name not in STATES)


def gate_files():
    files = [ROOT / n for n in ('README.md', 'AGENTS.md', 'mcp/README.md', 'benchmark/README.md')]
    files = [p for p in files if p.is_file()]
    files += sorted((ROOT / 'docs').rglob('*.md'))
    files += sorted((ROOT / '.agents' / 'skills').rglob('*.md'))
    files += sorted(p for p in FEATURES.iterdir() if p.is_dir() and p.name != 'archive')
    out = []
    for p in files:
        if p.is_dir():
            out += sorted(p.rglob('*.md'))
        else:
            out.append(p)
    return out


def main():
    legacy = {p.name for p in legacy_dirs()}
    dead_links, legacy_links = [], []
    for p in gate_files():
        text = p.read_text(encoding='utf-8-sig', errors='ignore')
        for link in re.findall(r'\]\(([^)]+)\)', text):
            target = link.split('#')[0]
            if not target or re.match(r'^(?:https?:|mailto:)', target):
                continue
            resolved = (p.parent / unquote(target)).resolve()
            if not resolved.exists():
                dead_links.append(f'{p.relative_to(ROOT)}: {link}')
            if any(name in link for name in legacy):
                legacy_links.append(f'{p.relative_to(ROOT)}: {link}')

    docs_plain = []
    for p in list((ROOT / 'docs').rglob('*.md')) + [ROOT / 'AGENTS.md']:
        text = p.read_text(encoding='utf-8-sig', errors='ignore')
        for name in legacy:
            if name in text:
                docs_plain.append(f'{p.relative_to(ROOT)}: {name}')

    bad_logs = []
    for state in STATES:
        for log in (ARCHIVE / state).rglob('log.md'):
            text = log.read_text(encoding='utf-8-sig', errors='ignore')
            missing = [s for s in SECTIONS if s not in text]
            if missing:
                bad_logs.append(f'{log.relative_to(ROOT)}: {",".join(missing)}')

    active = sorted(p for p in FEATURES.iterdir() if p.is_dir() and p.name != 'archive')
    archived = {s: sum(1 for _ in (ARCHIVE / s).rglob('log.md')) for s in STATES}

    print(f'active features          : {len(active)}')
    print(f'archived logs            : {archived}')
    print(f'legacy dirs remaining    : {len(legacy)}')
    print(f'gate links into legacy   : {len(legacy_links)}')
    for item in legacy_links:
        print('   ', item)
    print(f'dead links in gate files : {len(dead_links)}')
    for item in dead_links:
        print('   ', item)
    print(f'docs/AGENTS plain refs   : {len(docs_plain)}')
    for item in docs_plain:
        print('   ', item)
    print(f'archive logs w/o sections: {len(bad_logs)}')
    for item in bad_logs:
        print('   ', item)

    if '--legacy' in sys.argv:
        print('\nlegacy dirs:')
        for p in legacy_dirs():
            n = sum(1 for f in p.rglob('*') if f.is_file())
            print(f'   {p.name}: {n} files')


if __name__ == '__main__':
    main()
