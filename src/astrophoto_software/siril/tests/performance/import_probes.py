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

events = []
ORIGIN = time.time_ns() - time.perf_counter_ns()


@contextmanager
def span(key, kind, status, location, **metrics):
    start = ORIGIN + time.perf_counter_ns()
    tick = time.perf_counter_ns()
    cpu = time.thread_time_ns()
    try:
        yield metrics
    finally:
        elapsed = time.perf_counter_ns() - tick
        if kind not in {"ASYNC_WAIT", "SCHEDULING", "HTTP"}:
            metrics["cpu_ms"] = (time.thread_time_ns() - cpu) / 1e6
        events.append(
            dict(
                id=key, type=kind, status=status, location=location, lane=threading.get_ident(), start=start, end=start + elapsed, **metrics
            )
        )


async def chunks(stream):
    iterator = aiter(stream)
    while True:
        with span("upload.stream.receive", "ASYNC_WAIT", "external", "src/astrophoto/api/routes/media.py:75"):
            chunk = await anext(iterator, None)
        if chunk is None:
            break
        yield chunk


def worker(writer, chunk):
    with span("upload.stream.dispatch.worker", "FILE_WRITE", "expanded", "src/astrophoto/storage/media/uploads.py:98"):
        writer.write_upload_chunk(chunk)


def flush(work):
    (work / "project.json").write_text(json.dumps(events), encoding="utf8")


def setup_position(js, component):
    tag = f'__name: "{component}"'
    if js.count(tag) != 1:
        raise ValueError(f"Missing or ambiguous component: {component}")
    start = js.index(tag) + len(tag)
    body = js[start:].split("__name:", 1)[0]
    setup = re.search(r"(?m)^[ \t]*setup\([^\n]*?\)\s*\{", body)
    if not setup:
        raise ValueError(f"Missing setup: {component}")
    return start + setup.end()


def install(plugin, work):
    """Install timing hooks for the import workflow."""
    expanded = json.loads(Path(os.environ["IMPORT_PLAN"]).read_text())["expanded"]
    changes = {}
    if "form.render" in expanded:
        bundle = plugin / "js/main.js"
        js = bundle.read_text(encoding="utf8")
        pos = setup_position(js, "AssetImportDetails")
        mark = "if(window.measure) window.measure.marks.formSetup ??= performance.now();"
        js = js[:pos] + mark + js[pos:]
        if "form.render.fields" in expanded:
            pos = setup_position(js, "AssetSummaryRow")
            mark = "if(window.measure?.marks.formSetup!=null) (window.measure.marks.groups??=[]).push(performance.now());"
            js = js[:pos] + mark + js[pos:]
        bundle.write_text(js, encoding="utf8")
    subprocess.run(["node", "--check", plugin / "js/main.js"], check=True)
    subprocess.run(["node", "--check", Path(__file__).with_name("import_flow.mjs")], check=True)

    def wrap(path, prefix, key, kind, status="expandable", metrics="", index=None):
        file = plugin / "src/astrophoto" / path
        source = file.read_text(encoding="utf8")
        matches = sorted(
            [
                n
                for n in ast.walk(ast.parse(source))
                if isinstance(n, ast.stmt) and source.splitlines()[n.lineno - 1].strip().startswith(prefix)
            ],
            key=lambda n: n.lineno,
        )
        if index is None and len(matches) != 1:
            raise ValueError((path, prefix, len(matches)))
        node = matches[index or 0]
        location = f"src/astrophoto/{path}:{node.lineno}"
        header = f"with _perf_span({key!r},{kind!r},{status!r},{location!r}{metrics}):"
        extra = {
            "pixels": "_metrics['io_bytes']=source_pixel_array.nbytes",
            "native": "_metrics['copy_bytes']=0 if np.shares_memory(native_pixel_array, source_pixel_array) else source_pixel_array.nbytes",
            "bhwc": "_metrics['copy_bytes']=0 if np.shares_memory(image_pixel_matrix, channel_last_pixels) else channel_last_pixels.nbytes",
        }.get(key.split(".")[-1])
        if extra:
            header = header[:-1] + " as _metrics:"
        changes.setdefault(file, []).append((node.lineno - 1, node.end_lineno, header, extra))

    route = "api/routes/media.py"
    commit = "services/media/imports/commit.py"
    if "upload" in expanded:
        wrap(route, "upload_file_writer = await", "upload.open", "ASYNC_WAIT")
        wrap(route, "async for upload_chunk_bytes", "upload.stream", "ASYNC_WAIT")
        wrap(route, "upload_receipt_record = await", "upload.finish", "ASYNC_WAIT")
    if "background" in expanded:
        wrap(commit, "created_asset_count += _publish_image_batch", "background.batch", "FILE_MANAGEMENT")
        wrap(
            commit,
            "_finish_import_operation(",
            "background.complete",
            "DB_TRANSACTION",
            index=-1,
        )
    if "upload.stream" in expanded:
        wrap(
            route,
            "await run_blocking_work(",
            "upload.stream.dispatch",
            "SCHEDULING",
            metrics=", transfer_bytes=len(upload_chunk_bytes)",
            index=0,
        )
    if "background.batch" in expanded:
        publish = "services/media/imports/publish.py"

        def batch(prefix, key, kind="FILE_MANAGEMENT", index=None):
            wrap(publish, prefix, "background.batch." + key, kind, index=index)

        batch("staging_parent_directory =", "root")
        batch("media_runtime_service.managed_media_paths.ensure_media_directory(staging_parent_directory)", "mkdir")
        batch("staged_asset_directory = media_publication_service.create_asset_stage", "create", index=1)
        batch("with media_runtime_service.database_transaction_manager.open_write_transaction()", "preparing", "DB_TRANSACTION", 2)
        batch("stage_import_members(", "stage", "FILE_WRITE", 1)
        batch("with media_runtime_service.database_transaction_manager.open_write_transaction()", "publishing", "DB_TRANSACTION", 3)
        batch("media_runtime_service.managed_media_paths.ensure_media_directory(asset_publication_parent)", "directory")
        batch("import_unit_entries.published_asset_directory = media_publication_service.publish_asset_stage", "publish")
        batch("register_published_images(is_savepoint_isolated=False)", "register", "DB_TRANSACTION")
        if "background.batch.preparing" in expanded:
            batch(
                "update_media_operation(",
                "preparing.state",
                "DB_WRITE",
                2,
            )
            batch("_set_operation_item(", "preparing.item", "DB_WRITE", 1)
        if "background.batch.register" in expanded:
            batch("media_operation_record = get_media_operation(", "register.read", "DB_READ", -1)
            batch("created_asset_result = _register_imported_asset(", "register.asset", "DB_WRITE", -1)
            batch("update_media_operation(", "register.progress", "DB_WRITE", -1)
        if "background.batch.mkdir" in expanded:
            for prefix, key, kind in [
                ("media_directory_path = validate_storage_path(media_directory_path)", "validate", "VALIDATION"),
                ("resolve_checked_path(current_directory_path)", "root", "FILE_METADATA"),
                ("current_directory_path.mkdir()", "create", "FILE_MANAGEMENT"),
                ("validate_media_directory(current_directory_path)", "check", "FILE_METADATA"),
            ]:
                wrap(
                    "storage/media/paths.py", prefix, "background.batch.mkdir." + key, kind, "external" if key == "create" else "expandable"
                )
    upload = "storage/media/uploads.py"
    if "upload.stream.dispatch" in expanded:
        wrap(
            upload,
            "if self._upload_file_stream.write(upload_chunk_bytes)",
            "upload.stream.dispatch.worker.write",
            "FILE_WRITE",
            "external",
            ", io_bytes=len(upload_chunk_bytes)",
        )
    if "upload.finish" in expanded:
        for key, prefix, kind in [
            ("flush", "self._upload_file_stream.flush()", "FILE_WRITE"),
            ("sync", "os.fsync(self._upload_file_stream", "FILE_SYNC"),
            ("close", "self._upload_file_stream.close()", "FILE_MANAGEMENT"),
            ("identity", "upload_file_identity = verify_written_file", "FILE_METADATA"),
        ]:
            wrap(upload, prefix, "upload.finish." + key, kind, "expandable" if key == "identity" else "external", index=0)
    if "background.batch.stage" in expanded:
        stage = "background.batch.stage."
        staging = "storage/media/staging.py"
        matrix = "services/media/decoding/matrix.py"
        fits = "services/media/decoding/fits.py"
        wrap(staging, "assert_directory_identity(stage_file_path.parent", stage + "identity", "FILE_METADATA", index=0)
        wrap(fits, "source_pixel_array = fits_hdu_list[0].data", stage + "pixels", "FILE_READ", "external")
        wrap(fits, "native_pixel_array = _build_native_pixels(", stage + "native", "DATA_CONVERT")
        wrap(fits, "return source_pixel_array.byteswap(", stage + "native.swap", "DATA_CONVERT", "external")
        wrap(matrix, "channel_last_pixels =", stage + "layout", "DATA_LAYOUT", "atomic")
        wrap(matrix, "image_pixel_matrix = np.ascontiguousarray(", stage + "bhwc", "DATA_LAYOUT", "external")
        wrap(matrix, "_write_npy_matrix(output_stream_handle", stage + "save", "SERIALIZATION", "expanded")
        wrap(staging, "written_chunk_bytes = super().write", stage + "save.write", "FILE_WRITE", "external", ", io_bytes=chunk_size_bytes")
        wrap(staging, "os.fsync(bounded_stage_stream", stage + "sync", "FILE_SYNC", "external")
    if "background.complete" in expanded:
        wrap(
            commit,
            "with media_runtime_service.database_transaction_manager.open_write_transaction()",
            "background.complete.transaction",
            "DB_TRANSACTION",
            index=-1,
        )
        wrap(commit, "_release_completed_uploads(media_runtime_service", "background.complete.release", "FILE_MANAGEMENT", index=-1)
    if "submit" in expanded:
        wrap(commit, "with media_runtime_service.database_transaction_manager.open_read_session()", "submit.read", "DB_READ", index=0)
        wrap(
            commit,
            "with media_runtime_service.database_transaction_manager.open_write_transaction()",
            "submit.write",
            "DB_TRANSACTION",
            index=0,
        )
    if "preview" in expanded:
        preview = "services/media/imports/preview.py"
        for key, prefix, kind in [
            ("source", "import_source_snapshots = _build_upload_sources", "FILE_METADATA"),
            ("local", "import_source_snapshots = _resolve_import_sources", "FILE_METADATA"),
            ("names", "occupied_asset_names = _load_occupied_asset_names", "DB_READ"),
            ("inspect", "source_file_fingerprint, media_probe_result = _inspect_import_source", "VALIDATION"),
            ("matrix", "media_probe_result = plan_matrix_import", "VALIDATION"),
        ]:
            wrap(preview, prefix, "preview." + key, kind)
    for file, blocks in changes.items():
        lines = file.read_text(encoding="utf8").splitlines(keepends=True)
        original = lines
        lines = []
        for i, line in enumerate(original):
            covering = sorted((a, b, h, x) for a, b, h, x in blocks if a <= i < b)
            for depth, (start, _, header, _extra) in enumerate(covering):
                if i == start:
                    pad = " " * (len(line) - len(line.lstrip()) + 4 * depth)
                    lines.append(pad + header + "\n")
            lines.append("    " * len(covering) + line)
            for _, end, _, extra in covering:
                if extra and end == i + 1:
                    lines.append(" " * (len(line) - len(line.lstrip()) + 4 * len(covering)) + extra + "\n")

        # Resolve the test-side context manager after module initialization.
        lines.append("\nfrom import_probes import span as _perf_span\n")
        output = "".join(lines)
        if file.name == "media.py" and "upload.stream" in expanded:
            call = "incoming_http_request.content.iter_chunked(_UPLOAD_CHUNK_BYTES)"
            if output.count(call) != 1:
                raise ValueError("Missing chunk iterator")
            output = output.replace(call, "_perf_chunks(" + call + ")") + "from import_probes import chunks as _perf_chunks\n"
        if file.name == "media.py" and "upload.stream.dispatch" in expanded:
            output, matched_worker_replacement_count = re.subn(
                r"partial\(\s*upload_file_writer\.write_upload_chunk,\s*upload_chunk_bytes,\s*\)",
                "partial(_perf_worker, upload_file_writer, upload_chunk_bytes)",
                output,
            )
            if matched_worker_replacement_count != 1:
                raise ValueError("Missing upload chunk worker callback")
            patched_source_text = output + "from import_probes import worker as _perf_worker\n"
        else:
            patched_source_text = output
        compile(patched_source_text, str(file), "exec")
        file.write_text(patched_source_text, encoding="utf8")
