"""Group trusted resource declarations separately from optional algorithms."""

from astrophoto.nodes import SoftwareBundle, Text

from . import aggregate, collect_folder, collect_result, extract_file, extract_files, file_source, folder_source

core_nodes = SoftwareBundle(
    "core",
    Text("Common Nodes", "公用节点"),
    Text("Sources, selections and library imports.", "数据来源、选集和素材入库。"),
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
