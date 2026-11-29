"""Check the maintained documentation entrypoints after path changes."""

from pathlib import Path
import re
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
ENTRYPOINTS = (ROOT / 'README.md', ROOT / 'AGENTS.md', ROOT / 'mcp/README.md', ROOT / 'benchmark/README.md')


def slug(text):
    text = re.sub(r'<[^>]+>|[`*_~]', '', text.lower())
    return re.sub(r'\s', '-', re.sub(r'[^\w\-\s]', '', text))


def test_maintained_markdown_links_resolve():
    errors = []
    feature_root = ROOT / '.agents/features'
    active_features = sorted(path for path in feature_root.iterdir() if path.is_dir() and path.name != 'archive')
    maintained = sorted((ROOT / 'docs').rglob('*.md'))
    maintained.extend(sorted((ROOT / '.agents/skills').rglob('*.md')))
    for directory in active_features:
        maintained.extend(sorted(directory.rglob('*.md')))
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


def test_feature_pipeline_entrypoints_available():
    skill = ROOT / '.agents/skills/feature-pipeline'
    for name in ('PRD', 'DEV', 'TEST', 'REVIEW'):
        assert (skill / 'templates' / f'{name}.md').is_file()


def test_document_ownership_entrypoints_and_retired_paths():
    owned = (
        'architecture/overview.md', 'architecture/ownership.md', 'architecture/frontend.md',
        'domains/storage.md', 'domains/assets.md', 'domains/equipment.md', 'domains/siril.md',
        'domains/workflow.md', 'api/http/contracts.md', 'api/http/examples.md',
        'api/mcp/contracts.md', 'integrations/comfyui.md', 'integrations/mcp.md',
        'integrations/siril.md', 'development/testing.md',
    )
    for name in owned:
        path = ROOT / 'docs' / name
        assert path.is_file() and path.stat().st_size > 0, path
    assert not (ROOT / 'DESIGN_SYSTEM.md').exists()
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
