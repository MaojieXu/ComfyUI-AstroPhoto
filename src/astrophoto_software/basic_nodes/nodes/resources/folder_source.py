"""Declare the resource node that resolves a library sequence."""

from astrophoto.nodes import NodeDefinition, Output, Parameter, Preview, load_i18n

node_locale_catalog = load_i18n(__file__)

folder_path = Output("folder_path", node_locale_catalog.outputs.folder_path, "folder")

NODE = NodeDefinition(
    "AstroPhotoFolderSource",
    node_locale_catalog.title,
    (folder_path,),
    None,
    node_locale_catalog.description,
    parameters=(
        Parameter(
            "source",
            node_locale_catalog.parameters.source.label,
            "",
            resource="folder-source",
            summary=node_locale_catalog.parameters.source.summary,
            description=node_locale_catalog.parameters.source.description,
        ),
    ),
    components=(Preview(folder_path),),
    resource="folder",
)
