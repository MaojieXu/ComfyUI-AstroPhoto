from astrophoto_software.siril import session


def test_staged_input_removal_retries_windows_sharing_conflict(tmp_path, monkeypatch):
    staged = tmp_path / '_astrophoto_input_0.fit'
    staged.write_bytes(b'input')
    original = type(staged).unlink
    attempts = []
    def unlink(path, *args, **kwargs):
        if path == staged and not attempts:
            attempts.append(True)
            error = PermissionError('sharing violation')
            error.winerror = 32
            raise error
        return original(path, *args, **kwargs)
    monkeypatch.setattr(type(staged), 'unlink', unlink)
    assert session._outputs(tmp_path, {staged}, lambda: None, False) == {}
    assert attempts and not staged.exists()
