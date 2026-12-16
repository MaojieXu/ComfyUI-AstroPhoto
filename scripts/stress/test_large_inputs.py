"""Opt-in large workloads. Run with pytest scripts/stress from the repository root."""

import pytest
from fastmcp.exceptions import ToolError

from astrophoto_software.test.tests import test_batch, test_registration
from astrophoto_software.test.tests.cases import BATCH
from tests.backend import test_declarative_preview as preview
from tests.backend import test_operation_scheduler as scheduler
from tests.integration import test_canvas_preview_sequences as canvas
from tests.integration import test_catalog_pagination as catalog
from tests.integration import test_direct_import as upload
from tests.integration import test_library_mcp as library_mcp
from tests.integration import test_photography_library as library
from tests.integration import test_storage_init as storage_init


@pytest.mark.parametrize("name", BATCH)
@pytest.mark.parametrize("count", [17, 100])
def test_batch_parity(name, count, stars, sky, write, execute, tmp_path):
    test_batch.check_batch_parity(name, count, stars, sky, write, execute, tmp_path)


def test_frame_32_all_planes_one_version(graph, tmp_path):
    preview.check_frame_version(graph, tmp_path, count=33, selected=32)


def test_selection_changes_preview_and_execution_together(graph, tmp_path):
    preview.check_selection(graph, tmp_path, count=100, groups=[(17, 18), (12, 13)], single_number=32)


def test_full_size_crop(graph, tmp_path):
    preview.check_crop(graph, tmp_path, (4000, 6000), [601, 401, 2400, 1600], (801, 1201))


def test_batch_100_files_three_failures_and_stop_preserves_previous(graph, tmp_path):
    preview.check_skip_then_stop(graph, tmp_path, count=100, broken={"003.fit", "032.fit", "090.fit"})


def test_agent_frame_identity_and_independent_output_baselines(graph, tmp_path):
    preview.check_frame_identity(graph, tmp_path, count=100, selected=32)


def test_sequence_identity_and_rggb(tmp_path):
    canvas.check_sequence_identity(tmp_path, count=100, bad_index=9, selected_index=31, indices=(0, 10, 31, 99))


@pytest.mark.parametrize("record_count", [1000, 3000])
def test_catalog_pagination_with_unique_names(tmp_path, record_count):
    catalog.check_catalog_pages(tmp_path, record_count=record_count, limit=100)


def test_large_calibration_candidate_listing(tmp_path):
    catalog.check_calibration_pages(tmp_path, record_count=1000, limit=100)


def test_large_collection_unregistration_batches_and_rolls_back(tmp_path):
    library.check_collection_rollback(tmp_path, member_count=10_000)


def test_manifest_and_direct_upload_routes(host):
    upload.check_direct_upload(host, file_count=1000)


def test_retry_coalescing():
    scheduler.check_retry_coalescing(100)


def test_closing_scheduler():
    scheduler.check_closing_scheduler(100)


def test_more_than_sixteen_imports_are_accepted_and_finish(tmp_path, monkeypatch):
    library.check_queued_imports(tmp_path, monkeypatch, count=18)


@pytest.mark.parametrize("name", [name for name in test_registration.ALL if name not in test_registration.SCALED_PREVIEWS])
def test_scaled_preview(graph, execute, write, sky, stars, name):
    test_registration.check_native_preview(graph, execute, write, sky, stars, name, (2,))


@pytest.mark.parametrize("name", [name for name in BATCH if name not in test_batch.SINGLE_FRAME])
def test_single_frame_batch(name, stars, sky, write, execute, tmp_path):
    test_batch.check_batch_parity(name, 1, stars, sky, write, execute, tmp_path)


@pytest.mark.parametrize("batch", [False, True])
@pytest.mark.parametrize("area,factor", [
    (area, factor) for i, area in enumerate(preview.CROP_AREAS)
    for j, factor in enumerate(preview.CROP_FACTORS) if i != j
])
def test_other_crop_grids(graph, tmp_path, batch, area, factor):
    preview.check_crop_pair(graph, tmp_path, batch, area, factor)


@pytest.mark.parametrize("stage,failure,expected", [
    ("settings", "insufficient_space", "INSUFFICIENT_DISK_SPACE"),
    ("settings", "insufficient_space_winerror", "INSUFFICIENT_DISK_SPACE"),
    ("final_manifest", "denied", "STORAGE_PATH_UNWRITABLE"),
    ("final_manifest", "insufficient_space_winerror", "INSUFFICIENT_DISK_SPACE"),
])
def test_other_initialization_failures(root, monkeypatch, stage, failure, expected):
    storage_init.check_write_recovery(root, monkeypatch, stage, failure, expected)


def test_named_imports_with_project_edits(tmp_path):
    library_mcp.check_named_imports(tmp_path, project_check=_project_edits)


async def _project_edits(agent, call):
    await call('project_create', name='M31', notes='original')
    updated = await call('project_update', project_name='M31', new_name='M31')
    assert updated['notes'] == 'original'
    updated = await call('project_update', project_name='M31', notes='changed')
    assert updated['notes'] == 'changed'
    updated = await call('project_update', project_name='M31', notes=None)
    assert updated['notes'] is None
    await call('project_create_folders', project_name='M31', paths=['/Raw/L', '/Raw/R', '/Integrate'])
    await call('project_add_assets', project_name='M31', folder_path='/Raw/L',
               assets=[{'name': 'Lights', 'alias': 'Light frames'}, {'name': 'Dark'}])
    assert {item['asset_name'] for item in (await call('project_get', project_name='M31', path='/Raw/L'))['items']} == {'Lights', 'Dark'}
    detail = await call('project_get', project_name='M31', path='/Raw/L/Dark')
    assert detail['asset']['name'] == 'Dark' and 'reference' not in detail['asset']
    paths_seen, cursor = [], None
    while True:
        page = (await call('project_get', project_name='M31', recursive=True, limit=1)
                if cursor is None else await call('project_get', project_name='M31', continue_with=cursor))
        paths_seen.extend(item['path'] for item in page['items'])
        cursor = page['continue_with']
        if cursor is None:
            break
    assert paths_seen == ['/Integrate', '/Raw', '/Raw/L', '/Raw/L/Dark', '/Raw/L/Light frames', '/Raw/R']
    first = await call('project_get', project_name='M31', recursive=True, limit=1)
    invalid_cursor = await agent.call_tool('project_get', {'project_name': 'M31', 'path': '/Raw',
                                           'recursive': True, 'limit': 1, 'continue_with': first['continue_with']},
                                           raise_on_error=False)
    assert invalid_cursor.is_error
    collision = await agent.call_tool('project_create_folders', {'project_name': 'M31',
                                      'paths': ['/New', '/Raw/L/Dark/Sub']}, raise_on_error=False)
    assert collision.is_error
    assert '/New' not in [item['path'] for item in (await call('project_get', project_name='M31'))['items']]
    duplicate = await agent.call_tool('project_add_assets', {'project_name': 'M31', 'folder_path': '/Raw/R',
                                    'assets': [{'name': 'Dark2'}, {'name': 'Dark2'}]}, raise_on_error=False)
    assert duplicate.is_error
    assert (await call('project_get', project_name='M31', path='/Raw/R'))['items'] == []
    await call('project_update_node', project_name='M31', path='/Raw/L/Light frames', new_parent_path='/Raw/R')
    assert (await call('project_get', project_name='M31', path='/Raw/R'))['items'][0]['asset_name'] == 'Lights'
    preview = await call('project_impact', project_name='M31', path='/Raw/R')
    assert preview['affected_references'] == 1
    await call('project_create_folders', project_name='M31', paths=['/Raw/R/Added after preview'])
    with pytest.raises(ToolError, match='REVISION_CONFLICT'):
        await call('project_remove_node', project_name='M31', path='/Raw/R',
                   confirmation=preview['confirmation'], confirmed=True)
    preview = await call('project_impact', project_name='M31', path='/Raw/R')
    removed = await call('project_remove_node', project_name='M31', path='/Raw/R',
                         confirmation=preview['confirmation'], confirmed=True)
    assert removed['affected_folders'] == 1 and removed['affected_references'] == 1
    assert (await call('library_get', name='Lights'))['name'] == 'Lights'
    preview = await call('project_impact', project_name='M31')
    token = preview.pop('confirmation')
    assert preview == {'project_name': 'M31', 'path': '/', 'affected_references': 1, 'affected_folders': 3}
    await call('project_delete', project_name='M31', confirmation=token, confirmed=True)
    assert (await call('project_list'))['items'] == []
    assert (await call('library_get', name='Dark'))['name'] == 'Dark'
