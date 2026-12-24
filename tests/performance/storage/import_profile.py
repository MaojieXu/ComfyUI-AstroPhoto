"""Instrument only the synchronous benchmark runner, never a live host."""

import sys
import threading
from collections import Counter
from contextlib import ExitStack, contextmanager
from functools import wraps
from importlib import import_module
from time import perf_counter
from unittest.mock import patch

from astrophoto.core.filesystem.paths import resolve_checked_path
from astrophoto.database.connection import transactions
from astrophoto.database.connection.transactions import DatabaseTransactionManager
from astrophoto.services.assets import AssetService
from astrophoto.services.media import decoding
from astrophoto.services.media.decoding import fits as image_io
from astrophoto.services.media.imports import generated, publish
from astrophoto.storage.media import identity, publication, staging

preflight = import_module("astrophoto.services.media.imports.preview")


class Profile:
    def __init__(self):
        self.calls = Counter()
        self.seconds = Counter()
        self.exclusive = Counter()
        self.bytes = Counter()
        self.local = threading.local()
        self.lock = threading.Lock()

    @contextmanager
    def span(self, name):
        t = perf_counter()
        stack = self.local.__dict__.setdefault("stack", [])
        stack.append(0.0)
        try:
            yield
        finally:
            elapsed = perf_counter() - t
            nested = stack.pop()
            with self.lock:
                self.calls[name] += 1
                self.seconds[name] += elapsed
                self.exclusive[name] += elapsed - nested
            if stack:
                stack[-1] += elapsed

    def wrap(self, fn, name):
        @wraps(fn)
        def call(*args, **kw):
            with self.span(name):
                value = fn(*args, **kw)
                if name == "write_image_payload":
                    with self.lock:
                        self.bytes[name] += value.size_bytes
                return value

        return call

    def db(self, fn, name):
        @contextmanager
        def scope(*args, **kw):
            with self.span(name):
                with fn(*args, **kw) as tx:
                    yield tx

        return scope

    @contextmanager
    def active(self):
        with ExitStack() as stack:
            stack.enter_context(patch.object(decoding, "convert_to_fits", self.wrap(decoding.convert_to_fits, "convert_to_fits")))
            for key, transaction_metric_name in (("open_write_transaction", "db_write"), ("open_read_session", "db_read")):
                stack.enter_context(
                    patch.object(
                        DatabaseTransactionManager, key, self.db(getattr(DatabaseTransactionManager, key), transaction_metric_name)
                    )
                )
            for obj, key in [
                (transactions, "verify_database_identity"),
                (transactions, "_commit_write_transaction"),
                (image_io, "read_pixels"),
                (preflight, "_resolve_sources"),
                (generated, "_set_item"),
                (publish, "_set_item"),
                (AssetService, "get"),
                (publish, "_update_state"),
                (publish, "_update_item"),
                (publication, "add_staged_file"),
                (publication, "verify_asset_stage"),
                (publication, "publish_asset_stage"),
                (staging, "write_stage"),
                (staging, "write_image_payload"),
            ]:
                fn = getattr(obj, key)
                stack.enter_context(
                    patch.object(
                        obj,
                        key,
                        self.wrap(
                            fn, {"verify_database_identity": "verify_identity", "_commit_write_transaction": "_commit"}.get(key, key)
                        ),
                    )
                )
            for fn in (identity.file_identity, identity.regular_file, identity.directory_identity, resolve_checked_path):
                wrapped = self.wrap(fn, fn.__name__)
                for module in list(sys.modules.values()):
                    if getattr(module, "__name__", "").startswith("astrophoto.") and vars(module).get(fn.__name__) is fn:
                        stack.enter_context(patch.object(module, fn.__name__, wrapped))
            yield

    def record(self):
        return dict(calls=dict(self.calls), seconds=dict(self.seconds), exclusive=dict(self.exclusive), bytes=dict(self.bytes))
