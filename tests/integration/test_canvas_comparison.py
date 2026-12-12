"""Input identity, failures and worker ownership across live node comparisons."""

import asyncio
from dataclasses import replace
from threading import get_ident
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.errors import FailureEvidence, StorageError
from astrophoto.workflow.canvas.service import compare_node
from astrophoto.workflow.preview.inspection import NodeTuning


@pytest.fixture
def inspected(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    fits.writeto(source, np.ones((32, 32), dtype=np.float32))
    tuning = NodeTuning(SimpleNamespace())
    main = get_ident()

    def resolve(_source):
        assert get_ident() != main, "library and filesystem resolution blocked the host loop"
        return source

    monkeypatch.setattr(tuning, "_path", resolve)
    session, target = str(uuid4()), str(uuid4())
    reply = dict(preview_capability=True, private_source=str(source), node_id=8, target_id=target,
                 state="completed", parameters={})
    summary = asyncio.run(tuning.inspect(session, reply.copy()))
    request = dict(session_id=session, target_id=target, node_id=8, input_ref=summary["input_ref"])

    async def dispatch(page, payload, _command):
        assert page == session
        assert payload == {"action": "node_inspect", "node_id": 8, "target_id": target}
        return await tuning.inspect(page, reply.copy())

    return tuning, request, SimpleNamespace(dispatch=AsyncMock(side_effect=dispatch)), source


@pytest.mark.parametrize("condition", ["expired", "evicted", "session_id", "target_id", "node_id"])
def test_compare_checks_input_ownership_before_dispatch(inspected, condition):
    tuning, request, broker, _ = inspected
    ref = request["input_ref"]
    if condition == "expired":
        tuning.inputs[ref] = replace(tuning.inputs[ref], expires=0)
    elif condition == "evicted":
        tuning.inputs.pop(ref)
    else:
        request[condition] = 9 if condition == "node_id" else str(uuid4())
    with pytest.raises(StorageError, match="INPUT_REFERENCE_EXPIRED"):
        asyncio.run(compare_node(broker, tuning, request))
    broker.dispatch.assert_not_awaited()


@pytest.mark.parametrize("code", ["SOURCE_UNAVAILABLE", "SOURCE_NOT_FOUND", "SOURCE_UNREADABLE", "SOURCE_CHANGED"])
def test_compare_preserves_live_error(inspected, monkeypatch, code):
    tuning, request, broker, source = inspected

    def fail(_source):
        if code == "SOURCE_UNAVAILABLE":
            raise OSError("simulated read failure")
        raise StorageError(code, diagnostic=FailureEvidence("resolve_fits_location", "read_failed"))

    if code == "SOURCE_CHANGED":
        fits.writeto(source, np.ones((32, 128), dtype=np.float32), overwrite=True)
    else:
        monkeypatch.setattr(tuning, "_path", fail)
    with pytest.raises(StorageError) as caught:
        asyncio.run(compare_node(broker, tuning, request))
    assert caught.value.code == code
    if code == "SOURCE_UNAVAILABLE":
        assert caught.value.diagnostic == FailureEvidence("inspect_preview_input", "read_failed")
    elif code != "SOURCE_CHANGED":
        assert caught.value.diagnostic == FailureEvidence("resolve_fits_location", "read_failed")


def test_compare_resolves_and_renders_input_off_event_loop(inspected):
    tuning, request, broker, _ = inspected
    response = asyncio.run(compare_node(broker, tuning, request))
    assert response["input_ref"] == request["input_ref"]
    assert [item["side"] for item in response["images"]] == ["input"]


def test_compare_refuses_unaligned_region(inspected):
    tuning, request, broker, _ = inspected
    broker.dispatch = AsyncMock(return_value={
        "state": "completed", "input_ref": request["input_ref"],
        "current_result": {"result_id": str(uuid4()), "aligned": False},
    })
    with pytest.raises(StorageError, match="PREVIEW_UNALIGNED_USE_FULL"):
        asyncio.run(compare_node(broker, tuning, {**request, "view": "center"}))
