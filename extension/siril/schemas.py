"""Wire contracts for Siril software and preview requests."""

from typing import Annotated, Any

from pydantic import BeforeValidator, Field, StrictBool, TypeAdapter, ValidationError, model_validator

from ._dependencies import config, contract, errors


NonEmptyPath = Annotated[str, Field(min_length=1)]
PreviewFactor = Annotated[int, BeforeValidator(config.validate_preview_input_factor)]


def _display_factor(value):
    if type(value) is not int or value not in config.PREVIEW_INPUT_FACTORS:
        raise errors.StorageError("INVALID_PREVIEW_RESOLUTION")
    return value


DisplayFactor = Annotated[int, BeforeValidator(_display_factor)]
_id = TypeAdapter(contract.CanonicalId)


def _pilot_input_factor(value):
    if config.validate_preview_input_factor(value) != 1:
        raise errors.StorageError("INVALID_PREVIEW_RESOLUTION")
    return 1


PilotInputFactor = Annotated[int, BeforeValidator(_pilot_input_factor)]


def _executable_path(value):
    if not isinstance(value, str):
        raise errors.StorageError("SIRIL_EXECUTABLE_INVALID")
    return value


class SoftwarePath(contract.InputModel):
    path: Annotated[str, BeforeValidator(_executable_path)]


class SoftwareEnabled(contract.InputModel):
    enabled: bool


class SoftwareStatus(contract.OutputModel):
    os: str
    target_version: str
    state: str
    enabled: bool
    path: str | None = None
    version: str | None = None
    verified_at: str | None = None


class SoftwareCandidate(contract.OutputModel):
    path: str
    origin: str
    state: str
    version: str | None = None
    detected: str | None = None
    expected: str | None = None


class SoftwareDiscovery(contract.OutputModel):
    state: str
    candidates: list[SoftwareCandidate]


class CommandParameter(contract.OutputModel):
    name: str
    label: str
    default: bool | int | float
    help: str
    min: int | float | None
    max: int | float | None
    rgb_only: bool


class CommandEntry(contract.OutputModel):
    id: str
    node_id: str
    category: str
    category_zh: str
    title: str
    title_zh: str
    description: str
    description_zh: str
    usage: str
    scriptable: bool
    requires: list[str]
    build_feature: str | None
    search_aliases: list[str]
    preview: bool
    parameters: list[CommandParameter]


class CommandCatalogue(contract.OutputModel):
    version: str
    commands: list[CommandEntry]


class CropPreview(contract.InputModel):
    source: NonEmptyPath
    kind: str
    frame: str | None = None


class ResultPreview(contract.InputModel):
    owner: contract.CanonicalId
    image_path: NonEmptyPath
    input_factor: PreviewFactor = 2
    display_auto_stretch: StrictBool = True
    display_linked: StrictBool = True


class CommandPreview(contract.InputModel):
    owner: contract.CanonicalId
    parameters: dict[str, Any]
    asset_id: contract.CanonicalId | None = None
    image_path: NonEmptyPath | None = None
    formal_id: contract.CanonicalId | None = None
    input_factor: PreviewFactor = 2

    @model_validator(mode="after")
    def validate_source(self):
        if len(self.model_fields_set & {"asset_id", "image_path"}) != 1 or any(
            getattr(self, name) is None for name in self.model_fields_set & {"asset_id", "image_path", "formal_id"}
        ):
            raise ValueError("Required a single source and a valid formal result ID when provided")
        return self


class SingleImagePreview(ResultPreview):
    parameters: dict[str, Any]
    reference_path: Any = None


class AutoStretchPreview(CommandPreview):
    input_factor: PilotInputFactor = 1
    display_factor: DisplayFactor = 2
    display_linked: StrictBool = True


class AsinhPreview(SingleImagePreview):
    input_factor: PilotInputFactor = 1
    display_factor: DisplayFactor = 2
    display_linked: StrictBool = True


def parse_request(model, value):
    try:
        return model.model_validate(value)
    except ValidationError as exc:
        raise errors.StorageError("INVALID_REQUEST") from exc


def preview_id(value):
    try:
        return _id.validate_python(value)
    except ValidationError as exc:
        raise errors.StorageError("INVALID_REQUEST") from exc


def command_parameters(values, fields):
    # The parameter names depend on the selected command. Its adapter validates each value.
    if values.keys() != set(fields):
        raise errors.StorageError("INVALID_REQUEST")
    return values
