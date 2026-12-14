"""Register built-in Core nodes once in display order."""

from ..workflow import SoftwareBundle
from . import aggregate, collect_folder, collect_result, extract_file, extract_files, file_source, folder_source

CORE_BUNDLE = SoftwareBundle(id="core", nodes=(
    file_source.NODE, folder_source.NODE, aggregate.NODE, extract_file.NODE,
    extract_files.NODE, collect_result.NODE, collect_folder.NODE,
))
NODE_DEFINITIONS = CORE_BUNDLE.registrations
