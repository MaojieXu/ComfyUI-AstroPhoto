"""Register the five Core node declarations in display order."""

from ..workflow import SoftwareBundle
from .aggregate import AGGREGATE
from .collect_result import COLLECT_RESULT
from .extract_files import EXTRACT_FILES
from .file_source import NODE as FILE_SOURCE
from .folder_source import FOLDER_SOURCE

CORE_BUNDLE = SoftwareBundle(id="core", nodes=(FILE_SOURCE,))
NODE_DEFINITIONS = (*CORE_BUNDLE.registrations, FOLDER_SOURCE, AGGREGATE, EXTRACT_FILES, COLLECT_RESULT)
