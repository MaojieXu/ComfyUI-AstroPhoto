"""Exclusive wall time and sampled RSS for the single-threaded Asset coordinator."""

from collections import Counter
from contextlib import ExitStack, contextmanager
from threading import Event, Thread
from unittest.mock import patch

import psutil

from astrophoto.services.media.decoding import video
from astrophoto.services.media.imports import prepare
from astrophoto.storage.media import reading, staging

from .import_profile import Profile


class VideoProfile(Profile):
    def __init__(self):
        super().__init__()
        self.path = []
        self.rss = Counter()
        self.samples = Counter()
        self.process = psutil.Process()

    @contextmanager
    def span(self, name):
        self.path.append(name)
        try:
            with super().span(name):
                yield
        finally:
            self.path.pop()

    def iterate(self, items, name):
        iterator = iter(items)
        while True:
            with self.span(name):
                item = next(iterator, None)
            if item is None:
                return
            yield item
            del item

    @contextmanager
    def active(self):
        original_frames = video._frames
        original_ser = video.iter_ser_frames
        original_open = reading.open_source

        measure_frame_iteration = self.iterate

        class Decoder:
            def __init__(self, container):
                self.source_video_container = container

            def decode(self, track):
                return measure_frame_iteration(self.source_video_container.decode(track), "decode")

        def frames(container, *args):
            return self.iterate(original_frames(Decoder(container), *args), "frame_format")

        def ser(*args):
            return self.iterate(original_ser(*args), "ser_read")

        @contextmanager
        def opened(*args, **kwargs):
            with original_open(*args, **kwargs) as src:
                with self.span("source"):
                    yield src

        with ExitStack() as stack:
            stack.enter_context(super().active())
            for obj, key, name in [
                (prepare, "convert_to_ser", "convert"),
                (staging._BudgetedWriter, "write", "write"),
                (video, "write_ser", "ser_writer"),
            ]:
                stack.enter_context(patch.object(obj, key, self.wrap(getattr(obj, key), name)))
            stack.enter_context(patch.object(video, "_frames", frames))
            stack.enter_context(patch.object(video, "iter_ser_frames", ser))
            stack.enter_context(patch.object(reading, "open_source", opened))
            yield

    @contextmanager
    def sample(self):
        stop = Event()

        def observe():
            while not stop.wait(0.002):
                phase = self.path[-1] if self.path else "between"
                rss = self.process.memory_info().rss
                self.rss[phase] = max(rss, self.rss[phase])
                self.samples[phase] += 1

        thread = Thread(target=observe, daemon=True)
        self.baseline = self.process.memory_info().rss
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join()

    def metrics(self):
        return dict(
            **self.record(),
            rss=dict(self.rss),
            samples=dict(self.samples),
            rss_start=self.baseline,
            peak=max(self.rss.values(), default=self.baseline),
        )
