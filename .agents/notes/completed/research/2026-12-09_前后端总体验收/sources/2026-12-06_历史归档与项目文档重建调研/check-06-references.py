"""Audit Markdown and plain-text references after the fifth-phase archive rebuild.

Usage:
  python check-06-references.py                # summary only
  python check-06-references.py --detail       # summary + every finding
  python check-06-references.py --per-file     # summary + plain-text counts per file
  python check-06-references.py --json OUT     # summary + machine-readable detail
  python check-06-references.py --selftest     # positive/negative fixtures in a temp tree

Exit codes: 0 = no hard finding, 1 = dead link or invalid heading anchor, 2 = self-test failed.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[3]
THIS_FEATURE = Path(__file__).resolve().parent
ENTRYPOINTS = ('README.md', 'AGENTS.md', 'mcp/README.md', 'benchmark/README.md')

# Fixed source baseline: report-04 §7 (21 dirs) ∪ git HEAD archive tree (22 dirs, adds
# 2026-11-28-01/03) = 23. `2026-12-05-01-standardization` was tracked at
# `.agents/features/` rather than under `archive/`, hence its own legacy root.
# Counts are the per-directory file totals from report-04-file-inventory.json, raised to
# the HEAD tree counts where the inventory undercounted (see report-06 §3).
# Destination is the report-05 §5 mapping summary, not a per-file map.
LEGACY_SOURCES = (
    ('2026-11-22-01-mcp-storage-init', 'archive', 35, '40 场景：活动 14 / completed 26 / abandoned 2；附件见 report-05 §6.1'),
    ('2026-11-22-02-equipment-image-data-integration', 'archive', 26, '36 场景：活动 12 / completed 16 / abandoned 7；15 附件按场景搬迁'),
    ('2026-11-24-03-asset-equipment-storage-integration', 'archive', 54, '活动 6 / completed 6 / abandoned 2；22 附件 + 5 脱敏副本，RUN-001 截图入导入 Feature'),
    ('2026-11-25-04-agent-asset-management', 'archive', 14, '活动 8 / completed 12 / abandoned 2；3 份 RUN 回执搬迁'),
    ('2026-11-25-05-docs-reorganization', 'archive', 8, '17 篇 completed/refactor（文档入口、链接、生成、门禁）'),
    ('2026-11-25-06-v1-legacy-remediation', 'archive', 8, '活动 2 + 并入 6；AUDIT.md 入 2026-12-06_V1遗留收尾/evidence/'),
    ('2026-11-25-07-agent-knowledge-software', 'archive', 7, '8 活动 / 12 completed / 2 abandoned；知识检索与记忆类场景'),
    ('2026-11-27-01-contract-governance', 'archive', 11, '活动 6 / 归档 3（2 abandoned + 1 paused）/ 并入 1'),
    ('2026-11-27-02-frontend-host-alignment', 'archive', 4, '53 场景；DESIGN_SYSTEM.md 入设计系统场景证据'),
    ('2026-11-28-01-document-contract-governance', 'archive', 3, '并入 2026-11-25_文档体系重组 completed 与 11-28-02 合并来源段（report-04 §7 未列）'),
    ('2026-11-28-02-autostretch-node', 'archive', 7, '127 场景：completed 76 / 活动 41 / abandoned 或并入 10；4 份唯一载体入证据'),
    ('2026-11-28-03-asset-node-simplification', 'archive', 3, '并入 11-28-02 合并来源段（report-04 §7 未列）'),
    ('2026-11-29-01-node-localization-follow-up', 'archive', 5, '活动 17 / 并入 20 → 2026-12-06_节点双语与命令面；COMMANDS/DECISIONS 入证据'),
    ('2026-12-01-01-library-equipment-http', 'archive', 4, '59 场景：活动 19 / 归档 37 / 并入 3；http-behavior.md 入证据'),
    ('2026-12-01-02-preview-optimization', 'archive', 3, '预览统一设置、档位、保存恢复、原尺寸、最新优先等场景'),
    ('2026-12-04-01-architecture-redesign', 'archive', 13, '活动 11 / completed 7 / 并入 1；first-acceptance-story.md 入证据'),
    ('2026-12-05-01-data-directory-optimization', 'archive', 7, '并入 2026-11-22-01 同一批数据根搬迁/重置/多盘场景'),
    ('2026-12-05-01-standardization', 'features-root', 6, '18 活动场景；6 篇唯一载体入 2026-12-06_标准化历史验证台账与Pi审查缺口 等'),
    ('2026-12-05-02-mcp-lifecycle', 'archive', 4, 'MCP 内置生命周期、更新卸载重启、状态分离场景'),
    ('2026-12-05-03-library-integration', 'archive', 15, '并入 2026-12-01-01 同一批 59 场景'),
    ('2026-12-05-04-modular-node-interface', 'archive', 4, '并入 2026-12-06_节点接口单轨迁移 及派生场景'),
    ('2026-12-05-05-backend-architecture', 'archive', 3, '后端分层、路由声明、清单一致性场景'),
    ('2026-12-05-06-frontend-architecture', 'archive', 4, '并入 2026-11-27-02 同一批 53 场景中的架构与通知类'),
)
LEGACY_NAMES = tuple(name for name, _, _, _ in LEGACY_SOURCES)
LEGACY_SHORT_IDS = sorted({name[:13] for name in LEGACY_NAMES})
LINK_INTO_LEGACY = re.compile('|'.join(
    [re.escape(name) for name in LEGACY_NAMES] + [re.escape(short) + '/' for short in LEGACY_SHORT_IDS]))

# A plain-text legacy name counts as an explicitly marked historical identifier when its
# line carries one of these provenance markers, or when it sits in a log section whose
# contract is to record history (`## 影响文件`, `## 关键变化`). Everything else is
# reported for review, because a reader would take it as a location that can be opened.
HISTORICAL_MARKERS = (
    '历史', '旧 Feature', '旧Feature', '旧目录', '旧路径', '旧记录', '原路径', '来源', '归档',
    '迁出', '拆出', '已删除', '已退出', '已迁移', '已拆分', '已移出', '已失效', '不再存在',
    '移动｜', '删除｜',
)
HISTORY_SECTIONS = ('## 影响文件', '## 关键变化')

LINK_RE = re.compile(r'\]\(([^)\n]+)\)')
LINK_DEF_RE = re.compile(r'^\[[^\]]+\]:\s*(\S+)', re.M)
SHORT_ID_RE = re.compile(r'(\d{4}-\d{2}-\d{2}-\d{2})/')
HEADING_RE = re.compile(r'^#{1,6}\s+(.+?)\s*#*$', re.M)
LINE_ANCHOR_RE = re.compile(r'L([1-9]\d*)(?:-L([1-9]\d*))?')
EXTERNAL_RE = re.compile(r'^(?:https?:|mailto:|ftp:|data:)', re.I)
MAINTAINED_GROUPS = ('entry', 'docs', 'skills', 'active')


def slug(text):
    """GitHub-style heading anchor, matching tests/packaging/test_document_navigation.py."""
    text = re.sub(r'<[^>]+>|[`*_~]', '', text.lower())
    return re.sub(r'\s', '-', re.sub(r'[^\w\-\s]', '', text))


def scan_groups(root):
    """Return {group: [files]}; missing directories are skipped so fixtures can reuse this."""
    groups = {'entry': [], 'docs': [], 'skills': [], 'active': [], 'archive': [], 'reports': []}
    for name in ENTRYPOINTS:
        path = root / name
        if path.is_file():
            groups['entry'].append(path)
    if (root / 'docs').is_dir():
        groups['docs'] = sorted((root / 'docs').rglob('*.md'))
    if (root / '.agents/skills').is_dir():
        groups['skills'] = sorted((root / '.agents/skills').rglob('*.md'))
    feature_root = root / '.agents/features'
    if feature_root.is_dir():
        for directory in sorted(p for p in feature_root.iterdir() if p.is_dir()):
            if directory.name == 'archive':
                groups['archive'] = sorted(directory.rglob('*.md'))
                continue
            bucket = 'reports' if directory.name == THIS_FEATURE.name else 'active'
            groups[bucket].extend(sorted(directory.rglob('*.md')))
    return groups


def classify_line(line):
    return any(marker in line for marker in HISTORICAL_MARKERS)


def check_links(source, root, findings):
    """Validate relative link targets and heading anchors; return number of links checked."""
    text = source.read_text(encoding='utf-8-sig', errors='ignore')
    links = []
    for match in LINK_RE.finditer(text):
        links.append((match.group(1), text.count('\n', 0, match.start()) + 1))
    for match in LINK_DEF_RE.finditer(text):
        links.append((match.group(1), text.count('\n', 0, match.start()) + 1))
    checked = 0
    for link, line in links:
        target, separator, anchor = link.partition('#')
        target = target.strip().strip('<>').strip('"\'').split(' "')[0].strip()
        if EXTERNAL_RE.match(target):
            continue
        checked += 1
        path = (source.parent / unquote(target)).resolve() if target else source
        rel = relative(source, root)
        legacy = bool(LINK_INTO_LEGACY.search(link))
        if not path.exists():
            findings['dead_links'].append({
                'file': rel, 'line': line, 'link': link,
                'category': '失效链接·旧来源' if legacy else '失效链接',
            })
            continue
        if not (separator and anchor and path.is_file() and path.suffix == '.md'):
            continue
        contents = path.read_text(encoding='utf-8-sig', errors='ignore')
        if match := LINE_ANCHOR_RE.fullmatch(anchor):
            first, last = match.groups()
            if not int(first) <= int(last or first) <= len(contents.splitlines()):
                findings['bad_anchors'].append({'file': rel, 'line': line, 'link': link, 'category': '失效行锚'})
            continue
        headings = HEADING_RE.findall(contents)
        if unquote(anchor).lower() not in {slug(heading) for heading in headings}:
            findings['bad_anchors'].append({'file': rel, 'line': line, 'link': link, 'category': '无效标题锚点'})
    return checked


def check_plain_text(source, root, findings, group):
    """Collect plain-text legacy names: marked historical identifiers vs review candidates."""
    text = source.read_text(encoding='utf-8-sig', errors='ignore')
    rel = relative(source, root)
    surface = 'maintained' if group in MAINTAINED_GROUPS else 'historical'
    lines = text.splitlines()
    # Link targets are already validated by check_links; blank them so one path is not
    # reported twice under two categories.
    masked = LINK_RE.sub(lambda m: ']( ' + ' ' * len(m.group(1)) + ')', text).splitlines()
    seen = set()
    heading = ''
    for number, line in enumerate(masked, start=1):
        if line.startswith('## '):
            heading = line.strip()
        original = lines[number - 1]
        marked = classify_line(original) or heading in HISTORY_SECTIONS
        for name in LEGACY_NAMES:
            for match in re.finditer(re.escape(name), line):
                key = (number, match.start(), name)
                if key in seen:
                    continue
                seen.add(key)
                in_code = match.start() > 0 and line[:match.start()].count('`') % 2 == 1
                bucket = 'marked' if marked else 'unmarked'
                findings['plain'][bucket].append({
                    'file': rel, 'line': number, 'name': name, 'form': 'full', 'group': group,
                    'surface': surface, 'in_code': in_code, 'text': original.strip()[:200],
                })
        for match in SHORT_ID_RE.finditer(line):
            short = match.group(1)
            if short not in LEGACY_SHORT_IDS:
                continue
            if re.match(re.escape(short) + r'-[a-z]', line[match.start():]):
                continue
            bucket = 'marked' if marked else 'unmarked'
            findings['plain'][bucket].append({
                'file': rel, 'line': number, 'name': short, 'form': 'short', 'group': group,
                'surface': surface, 'in_code': False, 'text': original.strip()[:200],
            })


def check_manifest(root, findings):
    """Machine manifests under this Feature list the deleted sources by path; they are a
    historical snapshot, not an address list a reader can follow."""
    for source in sorted(THIS_FEATURE.glob('*.json')):
        text = source.read_text(encoding='utf-8-sig', errors='ignore')
        names = [name for name in LEGACY_NAMES if name in text]
        if not names:
            continue
        paths = [line for line in text.splitlines() if '"path"' in line and LINK_INTO_LEGACY.search(line)]
        findings['manifests'].append({
            'file': relative(source, root), 'names': len(names), 'paths': len(paths),
        })


def relative(path, root):
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def audit(root):
    """Run every check over `root` and return the findings dict."""
    findings = {'dead_links': [], 'bad_anchors': [], 'plain': {'marked': [], 'unmarked': []}, 'manifests': [], 'links': 0}
    groups = scan_groups(root)
    for group, files in groups.items():
        for source in files:
            findings['links'] += check_links(source, root, findings)
            check_plain_text(source, root, findings, group)
    if root == ROOT:
        check_manifest(root, findings)
    findings['groups'] = {group: len(files) for group, files in groups.items()}
    findings['legacy_on_disk'] = sorted(
        name for name, kind, _, _ in LEGACY_SOURCES
        if (root / '.agents/features' / name if kind == 'features-root' else root / '.agents/features/archive' / name).exists()
    )
    return findings


def selftest():
    """Positive and negative fixtures: a deleted-source link must be found, a marked
    historical identifier must not be reported as a usable link."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        dead_source = LEGACY_NAMES[0]
        short_id = LEGACY_NAMES[1][:13]
        (root / 'docs').mkdir()
        (root / 'AGENTS.md').write_text('# 规则\n\n## 命令与验证\n\n内容\n', encoding='utf-8')
        (root / 'docs/ok.md').write_text('# 正常\n\n[入口](../AGENTS.md#命令与验证)\n', encoding='utf-8')
        (root / 'docs/dead-legacy.md').write_text(
            f'# 失效\n\n[旧来源](../archive/{dead_source}/PRD.md)\n', encoding='utf-8')
        (root / 'docs/dead-short.md').write_text(
            f'# 短名失效\n\n[短名](../archive/{short_id}/DEV.md)\n', encoding='utf-8')
        (root / 'docs/bad-anchor.md').write_text('# 锚点\n\n[错](../AGENTS.md#不存在的章节)\n', encoding='utf-8')
        (root / 'docs/marked.md').write_text(
            f'# 历史\n\n- 2026-12-06｜移动｜`archive/{dead_source}/GOAL.md` → `evidence/GOAL.md`｜唯一载体。\n',
            encoding='utf-8')
        (root / 'docs/unmarked.md').write_text(
            f'# 未标记\n\n详见 archive/{dead_source}/07_CLOSE.md 第 35 行。\n'
            f'短名引用：{short_id}/GOAL.md:12。\n', encoding='utf-8')

        result = audit(root)
        dead = {item['file'] for item in result['dead_links']}
        categories = {item['category'] for item in result['dead_links']}
        anchors = {item['file'] for item in result['bad_anchors']}
        marked_files = {item['file'] for item in result['plain']['marked']}
        unmarked_files = {item['file'] for item in result['plain']['unmarked']}
        cases = (
            ('P1 指向已删除旧目录的链接被检出', dead == {'docs/dead-legacy.md', 'docs/dead-short.md'}),
            ('P2 旧来源链接均归类为旧来源', categories == {'失效链接·旧来源'}),
            ('P3 无效标题锚点被检出', anchors == {'docs/bad-anchor.md'}),
            ('P4 未标记旧路径进入复查分类', 'docs/unmarked.md' in unmarked_files),
            ('P5 短名旧标识被检出', any(item['form'] == 'short' for item in result['plain']['unmarked'])),
            ('N1 有效链接与锚点不被误报',
             not (dead | anchors) - {'docs/dead-legacy.md', 'docs/dead-short.md', 'docs/bad-anchor.md'}),
            ('N2 已标记历史标识不进入复查分类', 'docs/marked.md' not in unmarked_files),
            ('N3 已标记历史标识不被当作可用链接', 'docs/marked.md' not in dead),
            ('N4 已标记历史标识归类到历史', 'docs/marked.md' in marked_files),
        )
        failed = [name for name, ok in cases if not ok]
        for name, ok in cases:
            print(f'selftest {name:<28}: {"pass" if ok else "FAIL"}')
        if failed:
            raise SystemExit(2)


def print_summary(result):
    plain = result['plain']
    groups = result['groups']
    total = sum(groups.values())
    print(f'scan files            : {total} ({", ".join(f"{k} {v}" for k, v in groups.items())})')
    print(f'legacy sources (fixed): {len(LEGACY_SOURCES)}')
    print(f'legacy dirs on disk   : {len(result["legacy_on_disk"])}')
    for name in result['legacy_on_disk']:
        print(f'    {name}')
    print(f'relative links checked: {result["links"]}')
    print(f'dead links            : {len(result["dead_links"])}')
    print(f'  into legacy sources : {sum(1 for item in result["dead_links"] if "旧来源" in item["category"])}')
    print(f'invalid anchors       : {len(result["bad_anchors"])}')
    print(f'plain legacy (marked) : {len(plain["marked"])}')
    print(f'plain legacy (review) : {len(plain["unmarked"])}')
    for surface in ('maintained', 'historical'):
        for bucket, label in (('marked', 'history'), ('unmarked', 'review')):
            rows = [item for item in plain[bucket] if item['surface'] == surface]
            print(f'    {surface:<11}{label:<8}: {len(rows)}')
    print(f'legacy manifests      : {len(result["manifests"])}')


def print_detail(result):
    for item in result['dead_links'] + result['bad_anchors']:
        print(f'  [{item["category"]}] {item["file"]}:{item["line"]} {item["link"]}')
    for bucket, label in (('marked', '历史标识'), ('unmarked', '待复查')):
        for item in result['plain'][bucket]:
            print(f'  [{label}·{item["surface"]}] {item["file"]}:{item["line"]} {item["form"]} {item["name"]} | {item["text"]}')
    for item in result['manifests']:
        print(f'  [旧清单] {item["file"]}: {item["names"]} 个旧来源 / {item["paths"]} 条旧路径')


def print_per_file(result):
    counts = {}
    for bucket in ('marked', 'unmarked'):
        for item in result['plain'][bucket]:
            counts.setdefault((item['file'], item['surface']), [0, 0])[0 if bucket == 'marked' else 1] += 1
    for (file, surface), (marked, unmarked) in sorted(counts.items()):
        print(f'  {file}\t{surface}\t{marked}\t{unmarked}')


def main(argv):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--selftest' in argv:
        selftest()
        return 0
    result = audit(ROOT)
    print_summary(result)
    if '--detail' in argv:
        print_detail(result)
    if '--per-file' in argv:
        print_per_file(result)
    if '--json' in argv:
        out = Path(argv[argv.index('--json') + 1])
        detail = {key: value for key, value in result.items() if key != 'plain'}
        detail['plain'] = result['plain']
        detail['legacy_sources'] = [{'name': n, 'root': k, 'files': f, 'destination': d} for n, k, f, d in LEGACY_SOURCES]
        out.write_text(json.dumps(detail, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'json written          : {out}')
    return 1 if result['dead_links'] or result['bad_anchors'] else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
