"""Equipment and equipment-group input types."""

from typing import Annotated, Literal

from pydantic import Field

from ...api.equipment.models import TechnicalFields as TechnicalFields
from .shared import DatedSort

EquipmentType = Literal['camera', 'primary_optics', 'optical_accessory', 'filter', 'other']
Kind = Annotated[EquipmentType, Field(description='camera: main camera; primary_optics: telescope or lens; optical_accessory: main optical-path accessory; filter: imaging filter; other: other equipment or software.')]
Query = Annotated[str, Field(max_length=120, description='Case-insensitive substring search.')]
Name = Annotated[str, Field(min_length=1, max_length=120, description='Unique equipment or equipment group name.')]
ProductName = Annotated[str, Field(min_length=1, max_length=120, description='Product name or model; may be shared by multiple equipment items.')]
Notes = Annotated[str | None, Field(max_length=4000, description='Optional notes; null clears notes on update.')]
ArchiveFilter = Literal['active', 'archived', 'all']
Archive = Annotated[ArchiveFilter, Field(description='active: not archived; archived: archived only; all: both.')]
Sort = DatedSort
Ordering = Annotated[Sort, Field(description='name_asc/name_desc: name order; created_desc/updated_desc: newest first.')]

