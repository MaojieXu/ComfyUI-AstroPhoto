"""Register the five Core node declarations in display order."""

from .aggregate import AGGREGATE
from .collect_result import COLLECT_RESULT
from .extract_files import EXTRACT_FILES
from .file_source import FILE_SOURCE
from .folder_source import FOLDER_SOURCE

NODE_DEFINITIONS = (FILE_SOURCE, FOLDER_SOURCE, AGGREGATE, EXTRACT_FILES, COLLECT_RESULT)
