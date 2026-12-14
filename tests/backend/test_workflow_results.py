from pathlib import Path
from uuid import uuid4

import numpy as np
from astropy.io import fits

from astrophoto.storage.manager import fingerprint, source_stat
from astrophoto.app import AstroPhotoRuntime
from astrophoto.workflow.results import begin_prompt, end_prompt, publish_formal_result


def _check():
    pass


def _formal_version(storage):
    owner, version = str(uuid4()), str(uuid4())
    key = "outputs/image/result.fit"
    scope = storage.node_results.for_scope(owner)
    with scope.prepare() as temporary:
        work = Path(temporary)
        output = work / "version" / key
        output.parent.mkdir(parents=True)
        fits.writeto(output, np.zeros((16, 24), dtype=np.float32))
        directory = scope.publish_version(work, version)
    path = directory / key
    scope.mark_formal_version(version, key, expected_fingerprint=fingerprint(source_stat(path)))
    return owner, version, key, path


def test_publishing_a_formal_version_survives_the_prompt_and_releases_the_cache(tmp_path):
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {}, recover_cache=False)
    prompt = str(uuid4())
    begin_prompt(prompt)
    try:
        scope, version, key, path = _formal_version(storage)
        result = publish_formal_result(storage, scope=scope, version=version, relative_key=key)
        assert result.id
        original = path.read_bytes()
        storage.node_results.retire(scope)
        assert path.read_bytes() == original
        end_prompt(prompt)
        assert not path.exists()
        assert original
    finally:
        storage.close()
