"""Expose the independent CLI through the software registry."""

from astrophoto.nodes import (
    ExternalProgramDefinition,
    LocalizedTextValue,
    SoftwareBundleDefinition,
    SoftwareSettingDefinition,
    load_localized_node_catalog,
)

from .adapter import discovery, driver
from .registry import RC_ASTRO_NODE_DEFINITIONS

software_locale_catalog = load_localized_node_catalog(__file__)

RC_ASTRO_SOFTWARE_BUNDLE = SoftwareBundleDefinition(
    registered_software_identifier="rc_astro",
    software_display_name=software_locale_catalog.name,
    software_description_text=software_locale_catalog.description,
    declared_node_definitions=RC_ASTRO_NODE_DEFINITIONS,
    external_program_definition=ExternalProgramDefinition(
        download_location_url="https://www.rc-astro.com/stand-alone-rc-astro-tools-installation-instructions/",
        program_detection_callback=discovery.detect_rc_astro_executable,
        program_validation_callback=discovery.validate_rc_astro_executable,
        program_creation_callback=driver.RcAstroProgramDriver,
        product_management_callback=discovery.run_product_action,
        product_management_kind="licenses",
        validation_memory_bytes=128 * 1024**2,
        startup_memory_bytes=1024**3,
        runtime_setting_definitions=(
            SoftwareSettingDefinition(
                program_setting_id="device_index",
                setting_title_text=LocalizedTextValue("Compute device", "计算设备"),
                setting_description_text=LocalizedTextValue(
                    "Auto lets RC Astro select an available accelerator.", "自动模式由 RC Astro 选择可用的加速设备。"
                ),
                default_setting_value=0,
                minimum_allowed_value=0,
            ),
        ),
        apply_settings_callback=driver.apply_device_settings,
    ),
)
