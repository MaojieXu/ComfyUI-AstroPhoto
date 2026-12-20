"""Library asset, subframe, capture, and calibration input types."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, MISSING

from .shared import Name

AssetType = Literal["subframe_collection", "video", "master_frame", "image_result"]
FrameType = Literal["light", "dark", "flat", "bias", "dark_flat", "unknown"]
CalibrationState = Literal["calibrated", "uncalibrated", "unknown"]
FilterState = Literal["selected", "none", "unknown"]
Path = Annotated[str, Field(min_length=1, description="Path on the ComfyUI host.")]
Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]
NonNegative = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
CaptureText = Annotated[str, Field(min_length=1, max_length=256)]
Sources = Annotated[list[Path], Field(min_length=1, max_length=1000)]
CalibrationType = Literal['dark', 'flat', 'bias', 'dark_flat']
UnknownField = Literal['frame_type', 'master_type', 'calibration_state', 'exposure_seconds', 'iso', 'gain', 'offset',
                       'temperature_c', 'binning', 'readout_mode', 'equipment', 'filter', 'camera']
FileName = Annotated[str, Field(min_length=1, description='Exact filename; it must be unique in the collection.')]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CaptureFilters(Input):
    exposure_seconds: NonNegative | None = None
    iso: NonNegative | None = None
    gain: Number | None = None
    offset: Number | None = None
    binning: CaptureText | None = None
    readout_mode: CaptureText | None = None


class CaptureParameters(CaptureFilters):
    temperature_c: Number | None = Field(default=None, description="Recorded temperature in degrees Celsius.")


class EquipmentBinding(Input):
    equipment_group: Name | None = None
    camera: Name | None | MISSING = MISSING
    filter_state: FilterState | MISSING = MISSING
    filter_name: Name | None = None
