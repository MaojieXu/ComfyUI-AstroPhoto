"""Check the maintained documentation entrypoints after path changes."""

from pathlib import Path
import re
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
ENTRYPOINTS = (ROOT / 'README.md', ROOT / 'AGENTS.md', ROOT / 'benchmark/README.md')
FEATURE_ROOT = ROOT / '.agents/features'
FEATURE_STATES = {'active', 'abandoned', 'completed', 'paused'}
FEATURE_KINDS = {'feature', 'bugfix', 'refactor', 'research'}


def slug(text):
    text = re.sub(r'<[^>]+>|[`*_~]', '', text.lower())
    return re.sub(r'\s', '-', re.sub(r'[^\w\-\s]', '', text))


def test_maintained_markdown_links_resolve():
    errors = []
    maintained = sorted((ROOT / 'docs').rglob('*.md'))
    maintained.extend(sorted((ROOT / '.agents/skills').rglob('*.md')))
    maintained.extend(sorted((FEATURE_ROOT / 'active').rglob('*.md')))
    maintained.append(ROOT / 'src/astrophoto_software/siril/tests/README.md')
    maintained.append(ROOT / 'src/frontend/tests/README.md')
    for source in (*ENTRYPOINTS, *maintained):
        assert source.is_file(), source
        for link in re.findall(r'\]\(([^)]+)\)', source.read_text(encoding='utf-8-sig')):
            target, separator, anchor = link.partition('#')
            if re.match(r'^(?:https?:|mailto:)', target):
                continue
            path = (source.parent / unquote(target)).resolve() if target else source
            if not path.exists():
                errors.append(f'{source.relative_to(ROOT)}: {link}')
            elif separator and anchor and path.is_file() and path.suffix == '.md':
                contents = path.read_text(encoding='utf-8-sig')
                if match := re.fullmatch(r'L([1-9]\d*)(?:-L([1-9]\d*))?', anchor):
                    first, last = match.groups()
                    if not int(first) <= int(last or first) <= len(contents.splitlines()):
                        errors.append(f'{source.relative_to(ROOT)}: {link}')
                    continue
                headings = re.findall(r'^#{1,6}\s+(.+?)\s*#*$', contents, re.M)
                if unquote(anchor).lower() not in {slug(heading) for heading in headings}:
                    errors.append(f'{source.relative_to(ROOT)}: {link}')
    assert not errors, '\n'.join(errors)


LOG_SECTIONS = ('## 当前状态', '## 当前需求', '## 方案与决策', '## 验收场景', '## 影响文件', '## 关键变化')


def test_feature_lifespan_skill_and_state_logs_available():
    skill = ROOT / '.agents/skills/feature-lifespan/SKILL.md'
    assert skill.is_file(), skill
    contents = skill.read_text(encoding='utf-8-sig')
    assert all(section in contents for section in LOG_SECTIONS), skill
    assert {path.name for path in FEATURE_ROOT.iterdir() if path.is_dir()} == FEATURE_STATES
    logs = []
    for state in sorted(FEATURE_STATES):
        state_root = FEATURE_ROOT / state
        for kind in sorted(path for path in state_root.iterdir() if path.is_dir()):
            assert kind.name in FEATURE_KINDS, kind
            for directory in sorted(path for path in kind.iterdir() if path.is_dir()):
                log = directory / 'log.md'
                assert log.is_file(), log
                logs.append(log)
    assert logs, 'no feature logs follow the state/kind/name layout'
    incomplete = []
    for log in logs:
        text = log.read_text(encoding='utf-8-sig')
        missing = [section for section in LOG_SECTIONS if section not in text]
        if missing:
            incomplete.append(f'{log.relative_to(ROOT)}: {", ".join(missing)}')
    assert not incomplete, '\n'.join(incomplete)


def test_document_ownership_entrypoints_and_retired_paths():
    owned = (
        'README.md', 'architecture.md', 'development.md', 'api/README.md',
        'modules/assets.md', 'modules/equipment.md', 'modules/storage.md', 'modules/workflow.md',
        'modules/nodes.md', 'modules/siril.md', 'modules/frontend.md', 'modules/diagnostics.md',
        'modules/mcp.md', 'api/http/contracts.md', 'api/http/examples.md',
        'api/mcp/contracts.md', 'api/mcp/examples.md',
    )
    for name in owned:
        path = ROOT / 'docs' / name
        assert path.is_file() and path.stat().st_size > 0, path
    assert not (ROOT / 'DESIGN_SYSTEM.md').exists()
    for retired in ('architecture/overview.md', 'architecture/ownership.md', 'architecture/frontend.md',
                    'domains/storage.md', 'development/setup-and-testing.md', 'development/testing.md',
                    'integrations/mcp.md', 'product/requirements.md', 'api/http/routes.md',
                    'api/mcp/canvas.md', 'api/mcp/library.md'):
        assert not (ROOT / 'docs' / retired).exists(), retired
    assert not (ROOT / 'docs/api/http/catalog-contracts.md').exists()
    assert not list((ROOT / 'docs/architecture').glob('*2026-11-27.md'))


def test_maintained_docs_exclude_retired_contracts():
    retired = ('alembic', '/previews/autostretch', 'astrophoto_import_roots')
    hits = []
    for source in sorted((ROOT / 'docs').rglob('*')):
        if source.suffix not in {'.md', '.json'}:
            continue
        content = source.read_text(encoding='utf-8-sig').casefold()
        hits.extend((source.relative_to(ROOT), entry) for entry in retired if entry in content)
    assert not hits, hits
