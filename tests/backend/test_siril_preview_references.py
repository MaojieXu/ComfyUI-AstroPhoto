from types import SimpleNamespace

from extension.siril import previews


def test_preview_invalidates_when_reference_changes(tmp_path, monkeypatch):
    source = tmp_path / 'source.fit'
    reference = tmp_path / 'reference.fit'
    source.write_bytes(b'source')
    reference.write_bytes(b'reference')
    monkeypatch.setattr(previews.fits, 'resolve_input', lambda _runtime, value: (None, value))
    service = SimpleNamespace(runtime=object())
    revision = lambda path: [str(v) for v in previews.manager.fingerprint(previews.manager.source_stat(path))]
    job = SimpleNamespace(asset=source, values={'reference_path': reference}, result={'reference_revision': revision(reference)})
    expected = revision(source)
    assert previews.PreviewService._current_source_matches(service, job, expected)
    reference.write_bytes(b'changed reference data')
    assert not previews.PreviewService._current_source_matches(service, job, expected)
