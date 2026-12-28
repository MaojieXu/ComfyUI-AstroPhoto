"""Declare PixInsight availability without starting an instance on import."""

from astrophoto.nodes import (
    ExternalProgramDefinition,
    LocalizedTextValue,
    SoftwareBundleDefinition,
    SoftwareSettingDefinition,
    load_localized_node_catalog,
)

from .adapter import driver, session
from .registry import PIXINSIGHT_NODE_DEFINITIONS

software_locale_catalog = load_localized_node_catalog(__file__)

PIXINSIGHT_RUNTIME_SETTINGS = (
    SoftwareSettingDefinition(
        program_setting_id="background_enabled",
        setting_title_text=LocalizedTextValue("Run in background", "后台运行"),
        setting_description_text=LocalizedTextValue(
            "Hide the separate PixInsight window started by AstroPhoto. Turn off to view its console.",
            "隐藏 AstroPhoto 启动的独立 PixInsight 窗口。关闭后可查看处理日志。",
        ),
        default_setting_value=session.DEFAULT_WORKER_SETTINGS.is_background_enabled,
    ),
    SoftwareSettingDefinition(
        program_setting_id="idle_timeout_seconds",
        setting_title_text=LocalizedTextValue("Close when idle", "空闲自动退出"),
        setting_description_text=LocalizedTextValue(
            "Keep the instance ready between tasks. Longer waits reduce restarts but hold memory for longer.",
            "任务结束后保留实例，方便下次复用。等待越久，重新启动的次数越少，内存占用时间也越长。",
        ),
        default_setting_value=session.DEFAULT_WORKER_SETTINGS.idle_timeout_seconds,
        choice_option_values=(15, 30, 60, 120, 300),
        setting_unit_name="seconds",
    ),
    SoftwareSettingDefinition(
        program_setting_id="startup_timeout_seconds",
        setting_title_text=LocalizedTextValue("Startup timeout", "启动超时"),
        setting_description_text=LocalizedTextValue(
            "How long to wait for PixInsight to start. Increase this if loading modules takes longer.",
            "等待 PixInsight 启动的最长时间。加载模块较慢时可调高。",
        ),
        default_setting_value=session.DEFAULT_WORKER_SETTINGS.startup_timeout_seconds,
        minimum_allowed_value=1,
        setting_unit_name="seconds",
        is_advanced_setting=True,
    ),
    SoftwareSettingDefinition(
        program_setting_id="operation_timeout_seconds",
        setting_title_text=LocalizedTextValue("Task timeout", "单次任务超时"),
        setting_description_text=LocalizedTextValue(
            "Stop a single processing request after this time. Increase this for large images.",
            "超过此时间将停止本次处理。处理大幅图像时可调高。",
        ),
        default_setting_value=session.DEFAULT_WORKER_SETTINGS.operation_timeout_seconds,
        minimum_allowed_value=1,
        setting_unit_name="seconds",
        is_advanced_setting=True,
    ),
)

PIXINSIGHT_SOFTWARE_BUNDLE = SoftwareBundleDefinition(
    registered_software_identifier="pixinsight",
    software_display_name=software_locale_catalog.name,
    software_description_text=software_locale_catalog.description,
    declared_node_definitions=PIXINSIGHT_NODE_DEFINITIONS,
    external_program_definition=ExternalProgramDefinition(
        download_location_url="https://pixinsight.com/",
        program_detection_callback=driver.detect_pixinsight_executable,
        program_validation_callback=driver.validate_pixinsight_executable,
        program_creation_callback=driver.PixInsightProgramDriver,
        product_management_callback=driver.inspect_plugin_files,
        product_management_kind="plugins",
        program_shutdown_callback=session.pixinsight_session_manager.shutdown_pixinsight_session,
        idle_session_provider=session.pixinsight_session_manager.read_idle_session,
        startup_memory_bytes=1024**3,
        runtime_setting_definitions=PIXINSIGHT_RUNTIME_SETTINGS,
        apply_settings_callback=session.pixinsight_session_manager.apply_runtime_settings,
    ),
)
