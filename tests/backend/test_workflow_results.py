from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.errors import StorageError
from astrophoto.storage.manager import fingerprint, source_stat
from astrophoto.app import AstroPhotoRuntime
from astrophoto.workflow.results import FormalResult, begin_prompt, collect_formal_result, end_prompt, publish_formal_result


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


def test_same_prompt_copies_one_managed_result_and_releases_retired_cache(tmp_path):
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {}, recover_cache=False)
    prompt = str(uuid4())
    begin_prompt(prompt)
    try:
        scope, version, key, path = _formal_version(storage)
        result = publish_formal_result(storage, scope=scope, version=version, relative_key=key)
        storage.node_results.retire(scope)
        original = path.read_bytes()
        with pytest.raises(StorageError) as forged:
            collect_formal_result(storage, FormalResult(result.id), checkpoint=_check)
        assert forged.value.code == "FORMAL_RESULT_UNAVAILABLE"
        first = collect_formal_result(storage, result, checkpoint=_check)
        again = collect_formal_result(storage, result, checkpoint=_check)
        assert first["id"] == again["id"] == result.id
        assert storage.assets.resolve_asset(result.id).read_bytes() == path.read_bytes() == original
        end_prompt(prompt)
        assert not path.exists()
        assert storage.assets.resolve_asset(result.id).read_bytes() == original
        begin_prompt(prompt)
        with pytest.raises(StorageError) as stale:
            collect_formal_result(storage, result, checkpoint=_check)
        assert stale.value.code == "FORMAL_RESULT_UNAVAILABLE"
    finally:
        end_prompt(prompt)
        storage.close()


def test_modified_file_is_rejected_before_collecting(tmp_path):
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {}, recover_cache=False)
    lifecycle = str(uuid4())
    begin_prompt(lifecycle)
    try:
        scope, version, key, path = _formal_version(storage)
        result = publish_formal_result(storage, scope=scope, version=version, relative_key=key)
        path.write_bytes(b"modified")
        with pytest.raises(StorageError) as changed:
            collect_formal_result(storage, result, checkpoint=_check)
        assert changed.value.code == "SOURCE_CHANGED"
        storage.node_results.retire(scope)
    finally:
        end_prompt(lifecycle)
        storage.close()


def test_formal_result_records_producer_provenance_without_paths(tmp_path):
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {}, recover_cache=False)
    prompt = str(uuid4())
    begin_prompt(prompt)
    try:
        scope, version, key, path = _formal_version(storage)
        provenance = {"command_id": "autostretch", "parameters": {"targetbg": 0.25},
                      "source": {"kind": "asset", "asset_id": str(uuid4()), "sha256": "a" * 64},
                      "siril_version": "1.4.5", "workflow_id": "workflow-1", "node_id": "1"}
        result = publish_formal_result(storage, scope=scope, version=version, relative_key=key,
                                       provenance=provenance)
        asset = collect_formal_result(storage, result, checkpoint=_check)
        stored = asset["attributes"]["provenance"]
        assert stored["command_id"] == "autostretch"
        assert stored["parameters"] == {"targetbg": 0.25}
        assert stored["source"]["kind"] == "asset"
        assert len(stored["output_sha256"]) == 64
        assert "path" not in str(stored)
    finally:
        end_prompt(prompt)
        storage.close()
