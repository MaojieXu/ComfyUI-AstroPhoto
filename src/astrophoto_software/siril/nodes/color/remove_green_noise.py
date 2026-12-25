"""Remove green tint from RGB FITS images with Siril."""

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Select,
    Slider,
    Toggle,
    load_i18n,
)

from ...adapter.arguments import boolean_value, choice_value, ranged_number

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)

PROTECTION_METHODS = (
    "average_neutral",
    "maximum_neutral",
    "maximum_mask",
    "additive_mask",
)
MASK_PROTECTION_METHODS = ("maximum_mask", "additive_mask")
PROTECTION_TYPES = {
    "average_neutral": 0,
    "maximum_neutral": 1,
    "maximum_mask": 2,
    "additive_mask": 3,
}

PRESERVE_LIGHTNESS = Parameter.boolean(
    "preserve_lightness",
    localized_help_record=node_locale_catalog.parameters.preserve_lightness,
    default=True,
)
PROTECTION = Parameter.choice(
    "protection",
    localized_help_record=node_locale_catalog.parameters.protection,
    default="average_neutral",
    options=PROTECTION_METHODS,
)
AMOUNT = Parameter.float(
    "amount",
    localized_help_record=node_locale_catalog.parameters.amount,
    default=1.0,
    min=0.0,
    max=1.0,
    step=0.01,
)


def build_operation(
    preserve_lightness: bool,
    protection: str,
    amount: float,
) -> tuple[str, ...]:
    preserve = boolean_value("preserve lightness", preserve_lightness)
    method = choice_value("protection method", protection, PROTECTION_METHODS)
    amount_value = ranged_number("amount", amount, minimum=0.0, maximum=1.0)
    operation = ["rmgreen"]
    if not preserve:
        operation.append("-nopreserve")
    operation.append(str(PROTECTION_TYPES[method]))
    if method in MASK_PROTECTION_METHODS:
        operation.append(repr(amount_value))
    return tuple(operation)


def execute(ctx: NodeContext) -> None:
    operation = build_operation(
        ctx[PRESERVE_LIGHTNESS],
        ctx[PROTECTION],
        ctx[AMOUNT],
    )
    required_image_shape = ctx.env.inspect_image_shape(ctx[IMAGE])
    if len(required_image_shape) != 3 or required_image_shape[0] != 3:
        raise ValueError("Remove Green Noise requires a three-channel RGB FITS image")
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=operation,
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilRemoveGreenNoise",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(PRESERVE_LIGHTNESS, PROTECTION, AMOUNT),
    components=(
        Toggle(PRESERVE_LIGHTNESS),
        Select(PROTECTION),
        Slider(
            AMOUNT,
            visible_when=(PROTECTION, MASK_PROTECTION_METHODS),
        ),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
