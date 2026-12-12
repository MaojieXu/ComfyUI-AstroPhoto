"""Shared equipment input fields independent of service and transport."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

Positive = Annotated[FiniteFloat, Field(gt=0)]
PositiveInt = Annotated[int, Field(gt=0)]
DeviceText = Annotated[str, Field(min_length=1, max_length=120)]


class TechnicalFields(BaseModel):
    """Optional technical specifications shared by device creation and MCP."""

    model_config = ConfigDict(extra="forbid", strict=True)
    sensor_model: DeviceText | None = None
    pixel_size_um: Positive | None = None
    sensor_width_mm: Positive | None = None
    sensor_height_mm: Positive | None = None
    resolution_width_px: PositiveInt | None = None
    resolution_height_px: PositiveInt | None = None
    sensor_color: Literal["color", "mono"] | None = None
    aperture_mm: Positive | None = None
    focal_length_mm: Positive | None = None
    accessory_type: DeviceText | None = None
    magnification: Positive | None = None
    back_focus_mm: Positive | None = None
    filter_type: DeviceText | None = None
    center_wavelength_nm: Positive | None = None
    bandwidth_nm: Positive | None = None
    filter_size: DeviceText | None = None
