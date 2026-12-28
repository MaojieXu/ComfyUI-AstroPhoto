"""Apply measured pressure thresholds and hysteresis independently of pending allocations."""

from dataclasses import dataclass

from ...core.resource_budget import ResourcePressureLevelType

CACHE_TRIM_THRESHOLD_PERCENT = 60
IDLE_CLOSE_THRESHOLD_PERCENT = 70
BACKGROUND_PAUSE_THRESHOLD_PERCENT = 80
COMPUTE_PAUSE_THRESHOLD_PERCENT = 90
CRITICAL_PRESSURE_THRESHOLD_PERCENT = 95
RESUME_THRESHOLD_PERCENT = 70
RESUME_SAMPLE_COUNT = 2
RESOURCE_SAMPLE_INTERVAL_SECONDS = 0.25
WORKER_EXIT_TIMEOUT_SECONDS = 3
RESOURCE_PRESSURE_LEVELS = (
    (CRITICAL_PRESSURE_THRESHOLD_PERCENT,"critical"),
    (COMPUTE_PAUSE_THRESHOLD_PERCENT,"pause_compute"),
    (BACKGROUND_PAUSE_THRESHOLD_PERCENT,"pause_background"),
    (IDLE_CLOSE_THRESHOLD_PERCENT,"close_idle"),
    (CACHE_TRIM_THRESHOLD_PERCENT,"trim_cache"),
)


@dataclass(slots=True)
class ResourcePressureState:
    """Pause dispatch under sustained pressure and require two independent low samples."""

    current_pressure_level: ResourcePressureLevelType = "normal"
    is_background_paused: bool = False
    is_compute_paused: bool = False
    recovery_sample_count: int = 0

    def record_pressure_sample(self, memory_usage_percent: float | None, has_system_headroom: bool) -> None:
        """Record a real observation, never a status read or repeated poll.

        Args:
            memory_usage_percent: Current usage, excluding future growth, or absent on failure.
            has_system_headroom: Both physical and commit availability exceed the system reserve.
        """
        if memory_usage_percent is None:
            self.recovery_sample_count = 0
            return
        self.current_pressure_level = next(
            (pressure_level_name for pressure_threshold_percent,pressure_level_name in RESOURCE_PRESSURE_LEVELS
             if memory_usage_percent>=pressure_threshold_percent),"normal"
        )
        if not has_system_headroom or memory_usage_percent>=BACKGROUND_PAUSE_THRESHOLD_PERCENT:
            self.is_background_paused=True
        if not has_system_headroom or memory_usage_percent>=COMPUTE_PAUSE_THRESHOLD_PERCENT:
            self.is_compute_paused=True
        if not has_system_headroom or memory_usage_percent>=RESUME_THRESHOLD_PERCENT:
            self.recovery_sample_count=0
        elif self.is_background_paused or self.is_compute_paused:
            self.recovery_sample_count+=1
            if self.recovery_sample_count>=RESUME_SAMPLE_COUNT:
                self.is_background_paused=False
                self.is_compute_paused=False
                self.recovery_sample_count=0
