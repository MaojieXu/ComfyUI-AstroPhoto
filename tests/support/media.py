"""Shared media fixtures for service and protocol tests."""

from pathlib import Path
from uuid import uuid4

import numpy
import zarr
from sqlalchemy import select

from astrophoto.database.connection.transactions import DatabaseTransactionManager
from astrophoto.database.models.assets import AssetSourceRecord, ManagedFileRecord, MediaAssetRecord
from astrophoto.domain.equipment import normalize_search_name_key
from astrophoto.schemas.media import MediaImportInput, UploadedFileSource, UploadSourceItem
from astrophoto.services.media.imports.uploads import begin_media_upload, finish_media_upload
from astrophoto.services.media.operations import _mark_commit_unconfirmed
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.storage.media import ManagedMediaPaths
from astrophoto.storage.media import reading as media_file_reading_service
from astrophoto.storage.media.staging import write_image_directory


def measure_image_bytes(image_store_path: Path) -> int:
    """Measure all files belonging to one test image store."""
    return sum(image_part_path.stat().st_size for image_part_path in image_store_path.iterdir())


def read_fixture_pixels(image_store_path: Path) -> numpy.ndarray:
    """Read one registered image with the public Zarr reader."""
    return zarr.open_array(store=image_store_path, mode="r")[:]


def remove_fixture_image(image_store_path: Path) -> None:
    """Simulate a missing image without touching any unrecognized entries.

    Args:
        image_store_path: Isolated image directory created by the test.
    """
    (image_store_path / "zarr.json").unlink()
    (image_store_path / "c.0.0.0").unlink()
    image_store_path.rmdir()


def create_test_asset_directory(managed_media_paths: ManagedMediaPaths, asset_media_type: str, asset_directory_name: str):
    """Create one empty asset directory for a test that bypasses the importer.

    Args:
        managed_media_paths: Paths bound to the temporary library.
        asset_media_type: Category used for the managed parent.
        asset_directory_name: Unique fixture name, never an existing directory.
    """
    test_asset_dir = managed_media_paths.resolve_asset_directory(asset_media_type, asset_directory_name)
    managed_media_paths.ensure_media_directory(test_asset_dir.parent)
    test_asset_dir.mkdir()
    return test_asset_dir


def create_asset_file(
    database_transaction_manager: DatabaseTransactionManager,
    managed_media_paths: ManagedMediaPaths,
    *,
    asset_media_type: str = "image",
    asset_display_name: str = "Source",
    managed_file_name: str = "source.fit",
    source_pixel_array: numpy.ndarray | None = None,
) -> tuple[int, int, int]:
    """Register a real image array or a video placeholder with its physical identity.

    Args:
        database_transaction_manager: Database transaction manager for the isolated library.
        managed_media_paths: Managed-media path helper bound to the temporary library.
        asset_media_type: Asset media type stored in the fixture record.
        asset_display_name: Asset display name used for its managed directory.
        managed_file_name: Original filename shown in the asset record.
        source_pixel_array: Optional original samples in plane-first order.

    Returns:
        Asset ID, managed file ID and initial asset version.
    """
    managed_asset_directory = create_test_asset_directory(
        managed_media_paths,
        asset_media_type,
        asset_display_name,
    )
    if source_pixel_array is None:
        source_pixel_array = numpy.zeros((2, 2), dtype=numpy.int16)
    image_channel_count = source_pixel_array.shape[0] if source_pixel_array.ndim == 3 else 1
    image_height_pixels, image_width_pixels = source_pixel_array.shape[-2:]
    if asset_media_type == "video":
        stored_file_name = Path(managed_file_name).with_suffix(".ser").name
        (managed_asset_directory / stored_file_name).write_bytes(b"video")
        managed_file_identity_record = media_file_reading_service.read_managed_file_identity(
            managed_media_paths,
            managed_media_paths.build_asset_relative_key(asset_media_type, asset_display_name, stored_file_name),
        )
    else:
        stored_file_name = Path(managed_file_name).with_suffix(".zarr").name
        managed_file_identity_record = write_image_directory(managed_asset_directory / stored_file_name, source_pixel_array, None)
    with database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_asset_record = MediaAssetRecord(
            asset_media_type=asset_media_type,
            media_asset_origin="imported",
            media_asset_name=asset_display_name,
            asset_name_key=normalize_search_name_key(asset_display_name),
            media_asset_role="capture",
            asset_frame_type="light",
            is_asset_calibrated=False,
            media_asset_target="M31",
            asset_exposure_seconds=300.0,
        )
        database_write_transaction.database_write_session.add(media_asset_record)
        database_write_transaction.database_write_session.flush()
        database_write_transaction.database_write_session.add(
            ManagedFileRecord(
                media_asset_id=media_asset_record.media_asset_id,
                managed_file_position=0,
                managed_file_original_filename=managed_file_name,
                managed_file_stored_filename=stored_file_name,
                stored_name_key=stored_file_name.casefold(),
                managed_file_format="ser" if asset_media_type == "video" else "zarr",
                managed_file_size_bytes=managed_file_identity_record.media_size_bytes,
                image_width_pixels=image_width_pixels,
                image_height_pixels=image_height_pixels,
                image_channel_count=image_channel_count,
                managed_file_pixel_representation="mono" if image_channel_count == 1 else "rgb",
                managed_file_bit_depth=source_pixel_array.dtype.itemsize * 8,
                managed_file_sample_type=source_pixel_array.dtype.name,
                managed_file_registered_fingerprint=managed_file_identity_record.encode_file_identity(),
                managed_file_media_properties={"array_shape": [image_height_pixels, image_width_pixels, image_channel_count]},
                managed_file_conversion={"source_format": Path(managed_file_name).suffix[1:]},
            )
        )
        database_write_transaction.database_write_session.flush()
        created_asset_identifier = media_asset_record.media_asset_id
        created_file_identifier = database_write_transaction.database_write_session.scalar(
            select(ManagedFileRecord.managed_file_id).where(ManagedFileRecord.media_asset_id == media_asset_record.media_asset_id)
        )
        asset_row_version_value = media_asset_record.asset_row_version
    return (
        created_asset_identifier,
        created_file_identifier,
        asset_row_version_value,
    )


def create_two_frame_sequence(
    database_transaction_manager,
    media_library_service,
):
    """Seed an ordered pair of frames for sequence operations.

    Args:
        database_transaction_manager: Database transaction manager for the isolated library.
        media_library_service: Media library service owning managed-media paths.
    """
    (
        sequence_asset_identifier,
        first_sequence_file_identifier,
        sequence_row_version_value,
    ) = create_asset_file(
        database_transaction_manager,
        media_library_service.managed_media_paths,
        asset_media_type="sequence",
    )
    sequence_asset_directory = media_library_service.managed_media_paths.resolve_asset_directory(
        "sequence",
        "Source",
    )
    second_frame_path = sequence_asset_directory / "second.zarr"
    second_file_identity_record = write_image_directory(second_frame_path, numpy.ones((2, 2), dtype=numpy.int16), None)
    with database_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add(
            ManagedFileRecord(
                media_asset_id=sequence_asset_identifier,
                managed_file_position=1,
                managed_file_original_filename="second.fit",
                managed_file_stored_filename=second_frame_path.name,
                stored_name_key=second_frame_path.name.casefold(),
                managed_file_format="zarr",
                managed_file_size_bytes=second_file_identity_record.media_size_bytes,
                image_width_pixels=2,
                image_height_pixels=2,
                image_channel_count=1,
                managed_file_pixel_representation="mono",
                managed_file_bit_depth=16,
                managed_file_sample_type="int16",
                managed_file_registered_fingerprint=second_file_identity_record.encode_file_identity(),
                managed_file_media_properties={"array_shape": [2, 2, 1]},
                managed_file_conversion={"source_format": "fits", "conversion_method": "blosc_bitshuffle_lz4"},
            )
        )
        database_write_transaction.database_write_session.flush()
        second_sequence_file_identifier = database_write_transaction.database_write_session.scalar(
            select(ManagedFileRecord.managed_file_id).where(
                ManagedFileRecord.media_asset_id == sequence_asset_identifier,
                ManagedFileRecord.managed_file_position == 1,
            )
        )
    return (
        sequence_asset_identifier,
        first_sequence_file_identifier,
        second_sequence_file_identifier,
        sequence_row_version_value,
        second_frame_path,
    )


def create_derived_result_reference(
    database_transaction_manager: DatabaseTransactionManager, source_asset_id: int, source_file_id: int, result_asset_name: str
) -> int:
    """Commit a result asset referencing a specific registered source file.

    Args:
        database_transaction_manager: Transaction manager owning the isolated library.
        source_asset_id: Asset containing the referenced file.
        source_file_id: File recorded as the result's source.
        result_asset_name: Unique fixture name for the new result.

    Returns:
        Identifier of the result whose reference is now visible to other sessions.
    """
    with database_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_session = database_write_transaction.database_write_session
        derived_result_asset = MediaAssetRecord(
            asset_media_type="image",
            media_asset_origin="imported",
            media_asset_name=result_asset_name,
            asset_name_key=normalize_search_name_key(result_asset_name),
            asset_frame_type="light",
            media_asset_role="capture",
            is_asset_calibrated=False,
        )
        database_write_session.add(derived_result_asset)
        database_write_session.flush()
        derived_result_asset_id = derived_result_asset.media_asset_id
        database_write_session.add(
            AssetSourceRecord(
                result_asset_id=derived_result_asset_id,
                asset_source_position=0,
                source_asset_id=source_asset_id,
                asset_source_summary={},
                is_source_deleted=False,
                source_file_id=source_file_id,
            )
        )
    return derived_result_asset_id


def mark_media_operation_unconfirmed(
    media_library_service,
    media_operation_identifier,
):
    """Simulate an operation whose final outcome needs reconciliation.

    Args:
        media_library_service: Media operation service containing the operation.
        media_operation_identifier: Identifier of the operation to mark unconfirmed.
    """
    _mark_commit_unconfirmed(media_library_service, media_operation_identifier)
    operation_detail_record = read_operation_detail(
        media_library_service,
        media_operation_identifier,
    )
    assert operation_detail_record.operation_status_kind == "unconfirmed"
    assert operation_detail_record.operation_phase_kind == "committing"
    assert not operation_detail_record.is_cleanup_pending


def prepare_uploaded_media_input(
    media_library_service,
    uploaded_file_count,
):
    """Prepare the requested number of uploads for an import test.

    Args:
        media_library_service: Media upload service creating temporary upload content.
        uploaded_file_count: Number of uploaded image files to create.
    """
    uploaded_source_items = []
    for upload_index_value in range(uploaded_file_count):
        upload_identifier_text = str(uuid4())
        upload_writer_handle = begin_media_upload(
            media_library_service,
            upload_identifier_text,
        )
        upload_writer_handle.write_upload_chunk(b"FITS-CONTENT")
        finish_media_upload(media_library_service, upload_writer_handle)
        uploaded_source_items.append(
            UploadSourceItem(
                upload_id=upload_identifier_text,
                name=f"Light_{upload_index_value}.fit",
            )
        )
    return MediaImportInput(
        media_type="image",
        source=UploadedFileSource(kind="uploads", items=uploaded_source_items),
    )
