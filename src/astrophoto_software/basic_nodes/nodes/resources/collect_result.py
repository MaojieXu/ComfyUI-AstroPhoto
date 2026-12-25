"""Declare the resource node that collects an image result."""

from astrophoto.nodes import Input, NodeDefinition, Parameter, Preview, load_i18n

node_locale_catalog = load_i18n(__file__)

image_source = Input.image("source", label=node_locale_catalog.inputs.source)

NODE = NodeDefinition(
    "AstroPhotoCollectResult",
    node_locale_catalog.title,
    (),
    None,
    node_locale_catalog.description,
    inputs=(image_source,),
    parameters=(
        Parameter(
            "catalog",
            node_locale_catalog.parameters.catalog.label,
            "",
            resource="image-catalog",
            summary=node_locale_catalog.parameters.catalog.summary,
            description=node_locale_catalog.parameters.catalog.description,
        ),
    ),
    components=(Preview(image_source),),
    resource="collect_image",
    terminal=True,
)
