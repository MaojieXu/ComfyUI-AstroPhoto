"""Run synchronized benchmarks against one persistent asyncio event loop."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


class BenchmarkEventLoopRunner:
    """Run synchronized benchmarks on one persistent asyncio event loop."""

    def __init__(self) -> None:
        """Create the dedicated benchmark event loop."""
        self.dedicated_event_loop = asyncio.new_event_loop()

    def run_coroutine_to_completion(
        self,
        benchmark_work_coroutine: Coroutine[Any, Any, T],
    ) -> T:
        """Run one coroutine to completion on the benchmark loop.

        Args:
            benchmark_work_coroutine: Coroutine scheduled on the dedicated benchmark event loop.

        Returns:
            The coroutine result produced before the loop stops waiting.
        """
        return self.dedicated_event_loop.run_until_complete(benchmark_work_coroutine)

    def close_event_loop(self) -> None:
        """Shut down pending async generators and close the benchmark loop."""
        if not self.dedicated_event_loop.is_closed():
            self.dedicated_event_loop.run_until_complete(
                self.dedicated_event_loop.shutdown_asyncgens()
            )
            self.dedicated_event_loop.close()
