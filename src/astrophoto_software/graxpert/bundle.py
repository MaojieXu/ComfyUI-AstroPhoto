"""Declare GraXpert software management and runtime preferences."""

from astrophoto.nodes import (
    ExternalProgramDefinition,
    LocalizedTextValue,
    SoftwareBundleDefinition,
    SoftwareSettingDefinition,
    load_localized_node_catalog,
)

from .adapter import discovery, driver, models
from .registry import GRAXPERT_NODE_DEFINITIONS

software_locale_catalog = load_localized_node_catalog(__file__)

GRAXPERT_RUNTIME_SETTINGS = (
    SoftwareSettingDefinition(
        program_setting_id="gpu_acceleration",
        setting_title_text=LocalizedTextValue("GPU acceleration", "GPU 加速"),
        setting_description_text=LocalizedTextValue(
            "Allow GraXpert to accelerate AI processing. Disable if your graphics driver fails.",
            "允许 GraXpert 加速 AI 处理。显卡驱动报错时可关闭。",
        ),
        default_setting_value=True,
    ),
    SoftwareSettingDefinition(
        program_setting_id="ai_batch_size",
        setting_title_text=LocalizedTextValue("Parallel tiles", "图块并行数"),
        setting_description_text=LocalizedTextValue(
            "Reduce parallel denoising tiles if memory is limited.", "同时降噪的图块数。内存或显存不足时调低。"
        ),
        default_setting_value=4,
        choice_option_values=(1, 2, 4, 8, 16, 32),
        is_advanced_setting=True,
    ),
    SoftwareSettingDefinition(
        program_setting_id="operation_timeout_seconds",
        setting_title_text=LocalizedTextValue("Frame timeout", "单帧超时"),
        setting_description_text=LocalizedTextValue(
            "Stop GraXpert when a frame exceeds this duration.", "单帧处理超过此时间时停止本次进程。"
        ),
        default_setting_value=600,
        minimum_allowed_value=1,
        setting_unit_name="seconds",
        is_advanced_setting=True,
    ),
)

GRAXPERT_SOFTWARE_BUNDLE = SoftwareBundleDefinition(
    registered_software_identifier="graxpert",
    software_display_name=software_locale_catalog.name,
    software_description_text=software_locale_catalog.description,
    declared_node_definitions=GRAXPERT_NODE_DEFINITIONS,
    external_program_definition=ExternalProgramDefinition(
        download_location_url="https://graxpert.com/",
        program_detection_callback=discovery.detect_graxpert_executable,
        program_validation_callback=discovery.validate_graxpert_executable,
        program_creation_callback=driver.GraXpertProgramDriver,
        product_management_kind="models",
        product_management_callback=models.inspect_graxpert_models,
        runtime_signature_callback=models.get_model_signature,
        startup_memory_bytes=1024**3,
        validation_memory_bytes=256 * 1024**2,
        runtime_setting_definitions=GRAXPERT_RUNTIME_SETTINGS,
        apply_settings_callback=driver.apply_graxpert_runtime_settings,
    ),
)
