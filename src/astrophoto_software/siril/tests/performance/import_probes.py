"""Time only named statements in the isolated project's source tree."""

import ast
import json
import os
import re
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path

recorded_import_events = []
IMPORT_TIME_ORIGIN_NS = time.time_ns() - time.perf_counter_ns()


@contextmanager
def record_import_span(
    event_span_key,
    event_kind_name,
    event_status_name,
    event_location_path,
    **event_metric_values,
):
    """Record one instrumented import span and optional thread CPU timing.

    Args:
        event_span_key: Stable identifier of the measured import span.
        event_kind_name: Span category such as FILE_WRITE or DB_TRANSACTION.
        event_status_name: Expansion status assigned to the recorded span.
        event_location_path: Source location associated with the span.
        event_metric_values: Extra measured metric values stored on the span.

    Yields:
        Mutable metric mapping updated by instrumented span bodies.
    """
    start_time_ns = IMPORT_TIME_ORIGIN_NS + time.perf_counter_ns()
    tick_start_ns = time.perf_counter_ns()
    thread_cpu_start_ns = time.thread_time_ns()
    try:
        yield event_metric_values
    finally:
        elapsed_duration_ns = time.perf_counter_ns() - tick_start_ns
        if event_kind_name not in {"ASYNC_WAIT", "SCHEDULING", "HTTP"}:
            event_metric_values["cpu_ms"] = (
                time.thread_time_ns() - thread_cpu_start_ns
            ) / 1e6
        recorded_import_events.append(
            dict(
                id=event_span_key,
                type=event_kind_name,
                status=event_status_name,
                location=event_location_path,
                lane=threading.get_ident(),
                start=start_time_ns,
                end=start_time_ns + elapsed_duration_ns,
                **event_metric_values,
            )
        )


async def stream_import_chunks(request_upload_stream):
    """Yield upload chunks while timing each asynchronous stream wait.

    Args:
        request_upload_stream: Async iterator producing uploaded request chunks.

    Yields:
        Upload chunk bytes read from the request stream.
    """
    chunk_async_iterator = aiter(request_upload_stream)
    while True:
        with record_import_span(
            "upload.stream.receive",
            "ASYNC_WAIT",
            "external",
            "src/astrophoto/api/routes/media.py:75",
        ):
            upload_chunk_bytes = await anext(chunk_async_iterator, None)
        if upload_chunk_bytes is None:
            break
        yield upload_chunk_bytes


def write_import_worker_chunk(bounded_upload_writer, upload_chunk_bytes):
    """Write one uploaded chunk through the bounded upload writer.

    Args:
        bounded_upload_writer: Upload file writer owning the chunk write.
        upload_chunk_bytes: Upload chunk bytes written to storage.
    """
    with record_import_span(
        "upload.stream.dispatch.worker",
        "FILE_WRITE",
        "expanded",
        "src/astrophoto/storage/media/uploads.py:98",
    ):
        bounded_upload_writer.write_upload_chunk(upload_chunk_bytes)


def flush_import_probes(work_directory_path):
    """Write collected import span measurements into project.json.

    Args:
        work_directory_path: Benchmark workspace directory receiving project.json.
    """
    (work_directory_path / "project.json").write_text(
        json.dumps(recorded_import_events), encoding="utf8"
    )


def find_component_setup_offset(bundle_javascript_text, component_name_value):
    """Locate the insertion offset inside one JavaScript component setup block.

    Args:
        bundle_javascript_text: Frontend bundle source text containing the component.
        component_name_value: Vue component __name value to locate.

    Returns:
        Character offset immediately after the component setup block opener.
    """
    component_name_tag = f'__name: "{component_name_value}"'
    if bundle_javascript_text.count(component_name_tag) != 1:
        raise ValueError(
            f"Missing or ambiguous component: {component_name_value}"
        )
    setup_search_offset = (
        bundle_javascript_text.index(component_name_tag)
        + len(component_name_tag)
    )
    component_body_text = bundle_javascript_text[setup_search_offset:].split(
        "__name:", 1
    )[0]
    setup_function_match = re.search(
        r"(?m)^[ \t]*setup\([^\n]*?\)\s*\{", component_body_text
    )
    if not setup_function_match:
        raise ValueError(f"Missing setup: {component_name_value}")
    return setup_search_offset + setup_function_match.end()


def install_import_probes(plugin_directory_path, work_directory_path):
    """Install timing hooks for the import workflow.

    Args:
        plugin_directory_path: Disposable plugin copy receiving source instrumentation.
        work_directory_path: Benchmark workspace directory receiving probe artifacts.
    """
    expanded_plan_entries = json.loads(
        Path(os.environ["ASTROPHOTO_IMPORT_PLAN"]).read_text()
    )["expanded"]
    source_changes_by_file_path = {}
    if "form.render" in expanded_plan_entries:
        frontend_bundle_file_path = plugin_directory_path / "js/main.js"
        frontend_bundle_text = frontend_bundle_file_path.read_text(
            encoding="utf8"
        )
        source_insertion_offset = find_component_setup_offset(
            frontend_bundle_text, "AssetImportDetails"
        )
        inserted_measure_mark = (
            "if(window.measure) window.measure.marks.formSetup ??= performance.now();"
        )
        frontend_bundle_text = (
            frontend_bundle_text[:source_insertion_offset]
            + inserted_measure_mark
            + frontend_bundle_text[source_insertion_offset:]
        )
        if "form.render.fields" in expanded_plan_entries:
            source_insertion_offset = find_component_setup_offset(
                frontend_bundle_text, "AssetSummaryRow"
            )
            inserted_measure_mark = (
                "if(window.measure?.marks.formSetup!=null) "
                "(window.measure.marks.groups??=[]).push(performance.now());"
            )
            frontend_bundle_text = (
                frontend_bundle_text[:source_insertion_offset]
                + inserted_measure_mark
                + frontend_bundle_text[source_insertion_offset:]
            )
        frontend_bundle_file_path.write_text(
            frontend_bundle_text, encoding="utf8"
        )
    subprocess.run(
        ["node", "--check", plugin_directory_path / "js/main.js"],
        check=True,
    )
    subprocess.run(
        [
            "node",
            "--check",
            Path(__file__).with_name("import_flow.mjs"),
        ],
        check=True,
    )

    def wrap_statement_span(
        relative_module_path,
        statement_prefix_text,
        metric_key_name,
        event_kind_name,
        event_status_name="expandable",
        extra_metrics_arguments="",
        target_match_index=None,
    ):
        """Wrap matching Python statements in one timing context manager.

        Args:
            relative_module_path: Module path relative to the src/astrophoto source root.
            statement_prefix_text: Stripped statement prefix selecting target statements.
            metric_key_name: Metric identifier written into the timing span.
            event_kind_name: Span category recorded by the timing context manager.
            event_status_name: Expansion status assigned to the recorded span.
            extra_metrics_arguments: Extra keyword arguments appended to the span call.
            target_match_index: Optional match index when several statements match.
        """
        target_source_file_path = (
            plugin_directory_path / "src/astrophoto" / relative_module_path
        )
        target_source_text = target_source_file_path.read_text(encoding="utf8")
        matching_statement_nodes = sorted(
            [
                ast_statement_node
                for ast_statement_node in ast.walk(
                    ast.parse(target_source_text)
                )
                if isinstance(ast_statement_node, ast.stmt)
                and target_source_text.splitlines()[
                    ast_statement_node.lineno - 1
                ]
                .strip()
                .startswith(statement_prefix_text)
            ],
            key=lambda candidate_statement_node: candidate_statement_node.lineno,
        )
        if target_match_index is None and len(matching_statement_nodes) != 1:
            raise ValueError(
                (
                    relative_module_path,
                    statement_prefix_text,
                    len(matching_statement_nodes),
                )
            )
        selected_statement_node = matching_statement_nodes[
            target_match_index or 0
        ]
        source_location_text = (
            f"src/astrophoto/{relative_module_path}:{selected_statement_node.lineno}"
        )
        instrumentation_header_text = (
            f"with _perf_span({metric_key_name!r},{event_kind_name!r},"
            f"{event_status_name!r},{source_location_text!r}{extra_metrics_arguments}):"
        )
        extra_metrics_assignment = {
            "pixels": "_metrics['io_bytes']=source_pixel_array.nbytes",
            "native": "_metrics['copy_bytes']=0 if np.shares_memory(native_pixel_array, source_pixel_array) else source_pixel_array.nbytes",
            "bhwc": "_metrics['copy_bytes']=0 if np.shares_memory(image_pixel_matrix, channel_last_pixels) else channel_last_pixels.nbytes",
        }.get(metric_key_name.split(".")[-1])
        if extra_metrics_assignment:
            instrumentation_header_text = (
                instrumentation_header_text[:-1] + " as _metrics:"
            )
        source_changes_by_file_path.setdefault(
            target_source_file_path, []
        ).append(
            (
                selected_statement_node.lineno - 1,
                selected_statement_node.end_lineno,
                instrumentation_header_text,
                extra_metrics_assignment,
            )
        )

    route_module_path = "api/routes/media.py"
    commit_module_path = "services/media/imports/commit.py"
    if "upload" in expanded_plan_entries:
        wrap_statement_span(
            route_module_path,
            "upload_file_writer = await",
            "upload.open",
            "ASYNC_WAIT",
        )
        wrap_statement_span(
            route_module_path,
            "async for upload_chunk_bytes",
            "upload.stream",
            "ASYNC_WAIT",
        )
        wrap_statement_span(
            route_module_path,
            "upload_receipt_record = await",
            "upload.finish",
            "ASYNC_WAIT",
        )
    if "background" in expanded_plan_entries:
        wrap_statement_span(
            commit_module_path,
            "created_asset_count += _publish_image_batch",
            "background.batch",
            "FILE_MANAGEMENT",
        )
        wrap_statement_span(
            commit_module_path,
            "_finish_import_operation(",
            "background.complete",
            "DB_TRANSACTION",
            target_match_index=-1,
        )
    if "upload.stream" in expanded_plan_entries:
        wrap_statement_span(
            route_module_path,
            "await run_blocking_work(",
            "upload.stream.dispatch",
            "SCHEDULING",
            extra_metrics_arguments=", transfer_bytes=len(upload_chunk_bytes)",
            target_match_index=0,
        )
    if "background.batch" in expanded_plan_entries:
        publish_module_path = "services/media/imports/publish.py"

        def wrap_publish_batch(
            statement_prefix_text,
            metric_suffix_name,
            event_kind_name="FILE_MANAGEMENT",
            target_match_index=None,
        ):
            """Wrap one publish-stage statement with a batch timing span.

            Args:
                statement_prefix_text: Stripped statement prefix selecting the target.
                metric_suffix_name: Suffix appended to the background.batch metric id.
                event_kind_name: Span category recorded by the timing context manager.
                target_match_index: Optional match index when several statements match.
            """
            wrap_statement_span(
                publish_module_path,
                statement_prefix_text,
                "background.batch." + metric_suffix_name,
                event_kind_name,
                target_match_index=target_match_index,
            )

        wrap_publish_batch("staging_parent_directory =", "root")
        wrap_publish_batch(
            "media_runtime_service.managed_media_paths.ensure_media_directory(staging_parent_directory)",
            "mkdir",
        )
        wrap_publish_batch(
            "staged_asset_directory = media_publication_service.create_asset_stage",
            "create",
            target_match_index=1,
        )
        wrap_publish_batch(
            "with media_runtime_service.database_transaction_manager.open_write_transaction()",
            "preparing",
            "DB_TRANSACTION",
            2,
        )
        wrap_publish_batch(
            "stage_import_members(", "stage", "FILE_WRITE", 1
        )
        wrap_publish_batch(
            "with media_runtime_service.database_transaction_manager.open_write_transaction()",
            "publishing",
            "DB_TRANSACTION",
            3,
        )
        wrap_publish_batch(
            "media_runtime_service.managed_media_paths.ensure_media_directory(asset_publication_parent)",
            "directory",
        )
        wrap_publish_batch(
            "import_unit_entries.published_asset_directory = media_publication_service.publish_asset_stage",
            "publish",
        )
        wrap_publish_batch(
            "register_published_images(is_savepoint_isolated=False)",
            "register",
            "DB_TRANSACTION",
        )
        if "background.batch.preparing" in expanded_plan_entries:
            wrap_publish_batch(
                "update_media_operation(",
                "preparing.state",
                "DB_WRITE",
                2,
            )
            wrap_publish_batch(
                "_set_operation_item(", "preparing.item", "DB_WRITE", 1
            )
        if "background.batch.register" in expanded_plan_entries:
            wrap_publish_batch(
                "media_operation_record = get_media_operation(",
                "register.read",
                "DB_READ",
                -1,
            )
            wrap_publish_batch(
                "created_asset_result = _register_imported_asset(",
                "register.asset",
                "DB_WRITE",
                -1,
            )
            wrap_publish_batch(
                "update_media_operation(",
                "register.progress",
                "DB_WRITE",
                -1,
            )
        if "background.batch.mkdir" in expanded_plan_entries:
            for (
                statement_prefix_text,
                metric_suffix_name,
                event_kind_name,
            ) in [
                (
                    "media_directory_path = validate_storage_path(media_directory_path)",
                    "validate",
                    "VALIDATION",
                ),
                (
                    "resolve_checked_path(current_directory_path)",
                    "root",
                    "FILE_METADATA",
                ),
                (
                    "current_directory_path.mkdir()",
                    "create",
                    "FILE_MANAGEMENT",
                ),
                (
                    "validate_media_directory(current_directory_path)",
                    "check",
                    "FILE_METADATA",
                ),
            ]:
                wrap_statement_span(
                    "storage/media/paths.py",
                    statement_prefix_text,
                    "background.batch.mkdir." + metric_suffix_name,
                    event_kind_name,
                    "external"
                    if metric_suffix_name == "create"
                    else "expandable",
                )
    upload_module_path = "storage/media/uploads.py"
    if "upload.stream.dispatch" in expanded_plan_entries:
        wrap_statement_span(
            upload_module_path,
            "if self._upload_file_stream.write(upload_chunk_bytes)",
            "upload.stream.dispatch.worker.write",
            "FILE_WRITE",
            "external",
            ", io_bytes=len(upload_chunk_bytes)",
        )
    if "upload.finish" in expanded_plan_entries:
        for (
            metric_suffix_name,
            statement_prefix_text,
            event_kind_name,
        ) in [
            ("flush", "self._upload_file_stream.flush()", "FILE_WRITE"),
            ("sync", "os.fsync(self._upload_file_stream", "FILE_SYNC"),
            (
                "close",
                "self._upload_file_stream.close()",
                "FILE_MANAGEMENT",
            ),
            (
                "identity",
                "upload_file_identity = verify_written_file",
                "FILE_METADATA",
            ),
        ]:
            wrap_statement_span(
                upload_module_path,
                statement_prefix_text,
                "upload.finish." + metric_suffix_name,
                event_kind_name,
                "expandable"
                if metric_suffix_name == "identity"
                else "external",
                target_match_index=0,
            )
    if "background.batch.stage" in expanded_plan_entries:
        stage_metric_prefix = "background.batch.stage."
        staging_module_path = "storage/media/staging.py"
        matrix_module_path = "services/media/decoding/matrix.py"
        fits_module_path = "services/media/decoding/fits.py"
        wrap_statement_span(
            staging_module_path,
            "assert_directory_identity(stage_file_path.parent",
            stage_metric_prefix + "identity",
            "FILE_METADATA",
            target_match_index=0,
        )
        wrap_statement_span(
            fits_module_path,
            "source_pixel_array = fits_hdu_list[0].data",
            stage_metric_prefix + "pixels",
            "FILE_READ",
            "external",
        )
        wrap_statement_span(
            fits_module_path,
            "native_pixel_array = _build_native_pixels(",
            stage_metric_prefix + "native",
            "DATA_CONVERT",
        )
        wrap_statement_span(
            fits_module_path,
            "return source_pixel_array.byteswap(",
            stage_metric_prefix + "native.swap",
            "DATA_CONVERT",
            "external",
        )
        wrap_statement_span(
            matrix_module_path,
            "channel_last_pixels =",
            stage_metric_prefix + "layout",
            "DATA_LAYOUT",
            "atomic",
        )
        wrap_statement_span(
            matrix_module_path,
            "image_pixel_matrix = numpy.ascontiguousarray(",
            stage_metric_prefix + "bhwc",
            "DATA_LAYOUT",
            "external",
        )
        wrap_statement_span(
            matrix_module_path,
            "_write_npy_matrix(output_stream_handle",
            stage_metric_prefix + "save",
            "SERIALIZATION",
            "expanded",
        )
        wrap_statement_span(
            staging_module_path,
            "written_chunk_bytes = super().write",
            stage_metric_prefix + "save.write",
            "FILE_WRITE",
            "external",
            ", io_bytes=chunk_size_bytes",
        )
        wrap_statement_span(
            staging_module_path,
            "os.fsync(bounded_stage_stream",
            stage_metric_prefix + "sync",
            "FILE_SYNC",
            "external",
        )
    if "background.complete" in expanded_plan_entries:
        wrap_statement_span(
            commit_module_path,
            "with media_runtime_service.database_transaction_manager.open_write_transaction()",
            "background.complete.transaction",
            "DB_TRANSACTION",
            target_match_index=-1,
        )
        wrap_statement_span(
            commit_module_path,
            "_release_completed_uploads(media_runtime_service",
            "background.complete.release",
            "FILE_MANAGEMENT",
            target_match_index=-1,
        )
    if "submit" in expanded_plan_entries:
        wrap_statement_span(
            commit_module_path,
            "with media_runtime_service.database_transaction_manager.open_read_session()",
            "submit.read",
            "DB_READ",
            target_match_index=0,
        )
        wrap_statement_span(
            commit_module_path,
            "with media_runtime_service.database_transaction_manager.open_write_transaction()",
            "submit.write",
            "DB_TRANSACTION",
            target_match_index=0,
        )
    if "preview" in expanded_plan_entries:
        preview_module_path = "services/media/imports/preview.py"
        for (
            metric_suffix_name,
            statement_prefix_text,
            event_kind_name,
        ) in [
            (
                "source",
                "import_source_snapshots = _build_upload_sources",
                "FILE_METADATA",
            ),
            (
                "local",
                "import_source_snapshots = _resolve_import_sources",
                "FILE_METADATA",
            ),
            (
                "names",
                "occupied_asset_names = _load_occupied_asset_names",
                "DB_READ",
            ),
            (
                "inspect",
                "source_file_fingerprint, media_probe_result = _inspect_import_source",
                "VALIDATION",
            ),
            (
                "matrix",
                "media_probe_result = plan_matrix_import",
                "VALIDATION",
            ),
        ]:
            wrap_statement_span(
                preview_module_path,
                statement_prefix_text,
                "preview." + metric_suffix_name,
                event_kind_name,
            )
    for (
        target_source_file_path,
        source_change_blocks,
    ) in source_changes_by_file_path.items():
        source_file_lines = target_source_file_path.read_text(
            encoding="utf8"
        ).splitlines(keepends=True)
        original_source_lines = source_file_lines
        source_file_lines = []
        for source_line_index, source_line_text in enumerate(
            original_source_lines
        ):
            covering_source_changes = sorted(
                (
                    change_start_line,
                    change_end_line,
                    change_header_text,
                    change_extra_assignment,
                )
                for (
                    change_start_line,
                    change_end_line,
                    change_header_text,
                    change_extra_assignment,
                ) in source_change_blocks
                if change_start_line <= source_line_index < change_end_line
            )
            for change_nesting_depth, (
                change_start_line,
                _change_end_line,
                change_header_text,
                _change_extra_assignment,
            ) in enumerate(covering_source_changes):
                if source_line_index == change_start_line:
                    source_indentation_prefix = " " * (
                        len(source_line_text)
                        - len(source_line_text.lstrip())
                        + 4 * change_nesting_depth
                    )
                    source_file_lines.append(
                        source_indentation_prefix + change_header_text + "\n"
                    )
            source_file_lines.append(
                "    " * len(covering_source_changes) + source_line_text
            )
            for (
                _change_start_line,
                change_end_line,
                _change_header_text,
                change_extra_assignment,
            ) in covering_source_changes:
                if (
                    change_extra_assignment
                    and change_end_line == source_line_index + 1
                ):
                    source_file_lines.append(
                        " "
                        * (
                            len(source_line_text)
                            - len(source_line_text.lstrip())
                            + 4 * len(covering_source_changes)
                        )
                        + change_extra_assignment
                        + "\n"
                    )

        # Resolve the test-side context manager after module initialization.
        source_file_lines.append(
            "\nfrom import_probes import record_import_span as _perf_span\n"
        )
        instrumented_source_text = "".join(source_file_lines)
        if (
            target_source_file_path.name == "media.py"
            and "upload.stream" in expanded_plan_entries
        ):
            chunk_iterator_call_text = (
                "incoming_http_request.content.iter_chunked(_UPLOAD_CHUNK_BYTES)"
            )
            if instrumented_source_text.count(chunk_iterator_call_text) != 1:
                raise ValueError("Missing chunk iterator")
            instrumented_source_text = instrumented_source_text.replace(
                chunk_iterator_call_text,
                "_perf_chunks(" + chunk_iterator_call_text + ")",
            ) + "from import_probes import stream_import_chunks as _perf_chunks\n"
        if (
            target_source_file_path.name == "media.py"
            and "upload.stream.dispatch" in expanded_plan_entries
        ):
            (
                instrumented_source_text,
                worker_replacement_count,
            ) = re.subn(
                r"partial\(\s*upload_file_writer\.write_upload_chunk,\s*upload_chunk_bytes,\s*\)",
                "partial(_perf_worker, upload_file_writer, upload_chunk_bytes)",
                instrumented_source_text,
            )
            if worker_replacement_count != 1:
                raise ValueError("Missing upload chunk worker callback")
            compiled_source_text = (
                instrumented_source_text
                + "from import_probes import write_import_worker_chunk as _perf_worker\n"
            )
        else:
            compiled_source_text = instrumented_source_text
        compile(compiled_source_text, str(target_source_file_path), "exec")
        target_source_file_path.write_text(
            compiled_source_text, encoding="utf8"
        )
