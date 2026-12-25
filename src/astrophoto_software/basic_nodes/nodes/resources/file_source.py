"""Declare the resource node that resolves a library file."""

from astrophoto.nodes import NodeDefinition, Output, Parameter, Preview, load_i18n

node_locale_catalog = load_i18n(__file__)

imported_file = Output.image("file_path", label=node_locale_catalog.outputs.file_path)

NODE = NodeDefinition(
    "AstroPhotoFileSource",
    node_locale_catalog.title,
    (imported_file,),
    None,
    node_locale_catalog.description,
    parameters=(
        Parameter(
            "source",
            node_locale_catalog.parameters.source.label,
            "",
            resource="file-source",
            summary=node_locale_catalog.parameters.source.summary,
            description=node_locale_catalog.parameters.source.description,
        ),
    ),
    components=(Preview(imported_file),),
    resource="file",
)
