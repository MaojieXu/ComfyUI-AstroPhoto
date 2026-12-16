"""Audit Feature logs, scenarios, evidence and local links for phase 6.

Read-only. Prints a summary and per-log table rows; never writes project files.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FEATURES = ROOT / '.agents/features'
SECTIONS = ('## 当前状态', '## 当前需求', '## 方案与决策', '## 验收场景', '## 影响文件', '## 关键变化')
LINK = re.compile(r'\]\(([^)]+)\)')


def scenario_headings(text):
    part = text.split('## 验收场景', 1)
    body = part[1].split('\n## ', 1)[0] if len(part) > 1 else ''
    return re.findall(r'^### (.+)$', body, re.M)


def local_links(path, text):
    broken = []
    for link in LINK.findall(text):
        target = link.partition('#')[0]
        if not target or re.match(r'^(?:https?:|mailto:)', target):
            continue
        if not (path.parent / target).exists():
            broken.append(link)
    return broken


def audit():
    active = sorted(path for directory in FEATURES.iterdir()
                    if directory.is_dir() and directory.name != 'archive'
                    for path in directory.rglob('log.md'))
    archive = sorted((FEATURES / 'archive').glob('**/log.md'))
    rows = []
    for status, logs in (('active', active), ('archive', archive)):
        for log in logs:
            text = log.read_text(encoding='utf-8-sig', errors='replace')
            headings = scenario_headings(text)
            rows.append({
                'status': status,
                'path': log.relative_to(ROOT).as_posix(),
                'missing': [section for section in SECTIONS if section not in text],
                'scenarios': len(headings),
                'lines': len(text.splitlines()),
                'broken': local_links(log, text),
                'evidence': sum(1 for entry in (log.parent / 'evidence').rglob('*') if entry.is_file())
                if (log.parent / 'evidence').is_dir() else 0,
            })
    return rows


def main():
    rows = audit()
    counts = {}
    for row in rows:
        counts[row['status']] = counts.get(row['status'], 0) + 1
    print('logs', counts)
    print('missing sections', sum(1 for row in rows if row['missing']))
    print('multi-scenario', sum(1 for row in rows if row['scenarios'] > 1))
    print('zero-scenario', sum(1 for row in rows if row['scenarios'] == 0))
    print('broken local links', sum(len(row['broken']) for row in rows))
    print('evidence files', sum(row['evidence'] for row in rows))
    if '-v' in sys.argv:
        for row in rows:
            print(row['status'], row['scenarios'], row['lines'], row['evidence'], row['path'])
            if row['missing']:
                print('  missing:', ','.join(row['missing']))
            for link in row['broken']:
                print('  broken:', link)


if __name__ == '__main__':
    main()
