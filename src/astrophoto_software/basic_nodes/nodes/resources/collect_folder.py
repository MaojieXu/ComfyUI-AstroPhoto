"""Declare the resource node that collects a sequence into the library."""

from pathlib import Path

from astrophoto.nodes import Input, NodeDefinition, Parameter, Preview, load_i18n

node_locale_catalog = load_i18n(__file__)

folder_source = Input[tuple[Path, ...]]("source", "folder", node_locale_catalog.inputs.source)

NODE = NodeDefinition(
    "AstroPhotoCollectFolder",
    node_locale_catalog.title,
    (),
    None,
    node_locale_catalog.description,
    inputs=(folder_source,),
    parameters=(
        Parameter(
            "catalog",
            node_locale_catalog.parameters.catalog.label,
            "",
            resource="folder-catalog",
            summary=node_locale_catalog.parameters.catalog.summary,
            description=node_locale_catalog.parameters.catalog.description,
        ),
    ),
    components=(Preview(folder_source),),
    resource="collect_folder",
    terminal=True,
)
