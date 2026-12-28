"""Explicit Siril node catalog. Importing it never launches the CLI."""

from astrophoto.nodes import ExternalProgramDefinition, SoftwareBundleDefinition, load_localized_node_catalog

from .adapter import driver, session
from .adapter.image_bridge import siril_image_exchange_adapter
from .registry import SIRIL_NODE_DEFINITIONS

software_locale_catalog = load_localized_node_catalog(__file__)


def shutdown_siril_program() -> None:
    """Release both the command pipe and resident frame worker."""
    try:
        siril_image_exchange_adapter.close_image_exchange_worker()
    finally:
        session.shutdown_siril_session()


SIRIL_SOFTWARE_BUNDLE = SoftwareBundleDefinition(
    registered_software_identifier="siril",
    software_display_name=software_locale_catalog.name,
    software_description_text=software_locale_catalog.description,
    declared_node_definitions=SIRIL_NODE_DEFINITIONS,
    external_program_definition=ExternalProgramDefinition(
        download_location_url="https://siril.org/download/",
        program_detection_callback=driver.detect_siril_executable,
        program_validation_callback=driver.validate_siril_executable,
        program_creation_callback=driver.SirilCommandDriver,
        program_shutdown_callback=shutdown_siril_program,
        idle_session_provider=siril_image_exchange_adapter.read_idle_session,
        startup_memory_bytes=768 * 1024**2,
        validation_memory_bytes=128 * 1024**2,
    ),
)
