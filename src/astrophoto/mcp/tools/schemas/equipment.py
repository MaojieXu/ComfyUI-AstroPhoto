"""Equipment and equipment-group input types."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .shared import DatedSort

EquipmentType = Literal['camera', 'primary_optics', 'optical_accessory', 'filter', 'other']
Kind = Annotated[EquipmentType, Field(description='camera: main camera; primary_optics: telescope or lens; optical_accessory: main optical-path accessory; filter: imaging filter; other: other equipment or software.')]
Query = Annotated[str, Field(max_length=120, description='Case-insensitive substring search.')]
Name = Annotated[str, Field(min_length=1, max_length=120, description='Unique equipment or equipment group name.')]
ProductName = Annotated[str, Field(min_length=1, max_length=120, description='Product name or model; may be shared by multiple equipment items.')]
Notes = Annotated[str | None, Field(max_length=4000, description='Optional notes; null clears notes on update.')]
Sort = DatedSort
Ordering = Annotated[Sort, Field(description='name_asc/name_desc: name order; created_desc/updated_desc: newest first.')]



class TechnicalFields(BaseModel):
    """Optional equipment specifications; null clears a field on update."""
    model_config = ConfigDict(extra='forbid')

    sensor_model: str | None = None
    pixel_size_um: float | None = None
    sensor_width_mm: float | None = None
    sensor_height_mm: float | None = None
    resolution_width_px: int | None = None
    resolution_height_px: int | None = None
    sensor_color: Literal['color', 'mono'] | None = None
    aperture_mm: float | None = None
    focal_length_mm: float | None = None
    accessory_type: str | None = None
    magnification: float | None = None
    back_focus_mm: float | None = None
    filter_type: str | None = None
    center_wavelength_nm: float | None = None
    bandwidth_nm: float | None = None
    filter_size: str | None = None
