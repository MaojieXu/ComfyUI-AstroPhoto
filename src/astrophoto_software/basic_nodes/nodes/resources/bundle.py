"""Group trusted resource declarations separately from optional algorithms."""

from astrophoto.nodes import SoftwareBundle, load_i18n

from . import aggregate, collect_folder, collect_result, extract_file, extract_files, file_source, folder_source

software_locale_catalog = load_i18n(__file__)

core_nodes = SoftwareBundle(
    "core",
    software_locale_catalog.name,
    software_locale_catalog.description,
    (
        file_source.NODE,
        folder_source.NODE,
        aggregate.NODE,
        extract_file.NODE,
        extract_files.NODE,
        collect_result.NODE,
        collect_folder.NODE,
    ),
)
