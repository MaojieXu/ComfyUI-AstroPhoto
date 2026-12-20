"""Input types used by the library, project, and equipment-group tools."""

from typing import Annotated, Literal

from pydantic import Field

DatedSort = Literal["name_asc", "name_desc", "created_desc", "updated_desc"]
Name = Annotated[str, Field(min_length=1, max_length=120, description="Display name, in the original language.")]
Notes = Annotated[str, Field(min_length=1, max_length=4000)]
Limit = Annotated[int, Field(ge=1, le=100, description="Maximum number of results per page.")]
LogicalPath = Annotated[str, Field(pattern=r"^/", description="Logical project path; / is the project root.")]
