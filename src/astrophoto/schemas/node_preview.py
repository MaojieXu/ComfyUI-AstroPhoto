"""HTTP input for rendering an exact published node result."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from .schema_models import MAX_JAVASCRIPT_SAFE_INTEGER, ProtocolInputModel, ProtocolOutputModel, ResourceIdentifierValue
from .workflow import PortSlotIndex, WorkflowCallResult, WorkflowCanvasReference, WorkflowNodeId

SEARCH_ROUND_CANDIDATE_COUNT = 10

type NormalizedCoordinateValue = Annotated[float, Field(ge=0, le=1)]
type PreviewPixelExtentValue = Annotated[int, Field(ge=1, le=2048)]
type NormalizedCenterCoordinatePair = Annotated[list[NormalizedCoordinateValue], Field(min_length=2, max_length=2)]
type PreviewRegionSizePair = Annotated[list[PreviewPixelExtentValue], Field(min_length=2, max_length=2)]


class PreviewTargetSelector(ProtocolInputModel):
    """Identify one node result port and frame for preview rendering."""

    target_node_identifier: WorkflowNodeId = Field(alias="node_id")
    target_output_port_name: str | None = Field(default=None, min_length=1, alias="port")
    target_output_frame_index: PortSlotIndex = Field(default=0, alias="frame")
    expected_result_generation: ResourceIdentifierValue | None = Field(default=None, alias="expected_generation")
    preview_request_identifier: ResourceIdentifierValue | None = Field(default=None, alias="request_id")


class RefreshPreviewRequest(WorkflowCanvasReference, PreviewTargetSelector):
    """Refresh one preview target on its owning canvas."""

    pass


class PreviewDisplaySettings(ProtocolInputModel):
    """Configure display stretching and preview extent."""

    stretch_correction_mode: Literal["none", "normal", "strong"] = Field(default="normal", alias="stretch")
    stretch_pairing_scope: Literal["shared", "independent"] = Field(default="shared", alias="stretch_scope")
    is_display_pair_linked: bool = Field(default=True, alias="linked")
    preview_maximum_edge_pixels: PreviewPixelExtentValue = Field(default=1024, alias="max_edge")


class FullPreviewRequest(RefreshPreviewRequest, PreviewDisplaySettings):
    """Combine preview target selection with display settings."""

    pass


class ParameterSearchOptions(ProtocolInputModel):
    """Select candidate parameter indices for a guided comparison."""

    leader_candidate_indices: list[Annotated[int, Field(ge=1, le=SEARCH_ROUND_CANDIDATE_COUNT)]] | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        alias="leaders",
    )
    finalist_candidate_indices: list[Annotated[int, Field(ge=1, le=2 * SEARCH_ROUND_CANDIDATE_COUNT)]] | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        alias="finalists",
    )

    @model_validator(mode="after")
    def validate_ranked_candidates(self) -> Self:
        """Validate follow-up finalists and distinct candidate selections."""
        if self.finalist_candidate_indices and not self.leader_candidate_indices:
            raise ValueError("Finalists require first-round leaders")
        for candidate_index_pair in (self.leader_candidate_indices, self.finalist_candidate_indices):
            if candidate_index_pair and candidate_index_pair[0] == candidate_index_pair[1]:
                raise ValueError("Choose two distinct candidates")
        return self


class PreviewRegionRequest(ProtocolInputModel):
    """One normalized center and a bounded source-pixel inspection window."""

    normalized_region_center: NormalizedCenterCoordinatePair = Field(alias="center")
    region_size_pixels: Annotated[list[Annotated[int, Field(ge=1, le=512)]], Field(min_length=2, max_length=2)] = Field(alias="size")


class PreviewRegionSelectionSettings(ProtocolInputModel):
    """Request multiple matched regions in one observation."""

    selected_preview_regions: list[PreviewRegionRequest] | None = Field(None, min_length=1, max_length=9, alias="regions")


class ParameterComparisonRequest(FullPreviewRequest, PreviewRegionSelectionSettings):
    """Configure a multi-variant parameter comparison request."""

    parameter_variant_changes: list[Annotated[dict[str, bool | int | float], Field(min_length=1)]] | None = Field(
        default=None,
        min_length=1,
        max_length=10,
        alias="variants",
        description="Ordered changes relative to current parameters.",
    )
    parameter_search_options: ParameterSearchOptions | None = Field(default=None, alias="search")
    parameter_comparison_identifier: ResourceIdentifierValue | None = Field(None, alias="comparison_id")
    selected_candidate_identifiers: list[ResourceIdentifierValue] | None = Field(None, min_length=1, max_length=10, alias="candidate_ids")
    display_reference_kind: Literal["current"] | None = Field(None, alias="display_reference")
    should_include_region_statistics: bool = Field(False, alias="statistics")
    is_region_only: bool = Field(False, alias="regions_only")
    preview_maximum_edge_pixels: Annotated[int, Field(ge=128, le=1024)] = Field(default=512, alias="max_edge")
    stretch_correction_mode: Literal["none", "normal", "strong"] = Field(default="none", alias="stretch")
    stretch_pairing_scope: Literal["shared", "independent"] = Field(default="independent", alias="stretch_scope")

    @model_validator(mode="after")
    def validate_comparison_mode(self) -> Self:
        """Require exactly one explicit or searched comparison mode."""
        if sum(comparison_mode_option is not None for comparison_mode_option in (
            self.parameter_variant_changes, self.parameter_search_options, self.parameter_comparison_identifier
        )) != 1:
            raise ValueError("Provide either variants or search or a comparison reference")
        if bool(self.parameter_comparison_identifier) != bool(self.selected_candidate_identifiers):
            raise ValueError("Provide comparison_id and candidate_ids together")
        if self.selected_candidate_identifiers and len(set(self.selected_candidate_identifiers)) != len(self.selected_candidate_identifiers):
            raise ValueError("Select each candidate only once")
        if self.is_region_only and not (self.selected_preview_regions or self.parameter_comparison_identifier):
            raise ValueError("regions_only requires regions")
        if self.display_reference_kind and self.stretch_pairing_scope != "shared":
            raise ValueError("Use shared stretch_scope with current")
        if (
            self.parameter_search_options
            and self.parameter_search_options.leader_candidate_indices
            and self.expected_result_generation is None
        ):
            raise ValueError("Pin the original preview generation for follow-up rounds")
        return self


class PreviewRegionSettings(ProtocolInputModel):
    """Select a normalized preview region and coordinate scale."""

    normalized_region_center: NormalizedCenterCoordinatePair = Field(
        default_factory=lambda: [0.5, 0.5],
        alias="center",
    )
    region_size_pixels: PreviewRegionSizePair = Field(
        default_factory=lambda: [512, 512],
        alias="size",
    )
    pixel_scale_mode: Literal["native", "matched"] = Field(default="native", alias="scale")


class CroppedPreviewRequest(FullPreviewRequest, PreviewRegionSettings):
    """Request a cropped preview of one region."""

    pass


class TiledPreviewRequest(FullPreviewRequest, PreviewRegionSelectionSettings):
    """Request tiled high-resolution inspection of a preview."""

    inspection_grid_layout: Literal["corners_center", "grid_3x3"] = Field(default="corners_center", alias="layout")
    inspection_tile_edge_pixels: Annotated[int, Field(ge=1, le=512)] = Field(default=384, alias="tile_size")


class ComparisonPreviewRequest(WorkflowCanvasReference, PreviewDisplaySettings, PreviewRegionSettings, PreviewRegionSelectionSettings):
    """Compare two preview targets over the same display region."""

    stretch_pairing_scope: Literal["shared", "independent"] = Field(default="independent", alias="stretch_scope")
    before_target_selector: PreviewTargetSelector = Field(alias="before")
    after_target_selector: PreviewTargetSelector = Field(alias="after")
    pixel_scale_mode: Literal["native", "matched"] = Field(default="matched", alias="scale")


class RenderedPreviewImageRecord(ProtocolOutputModel):
    """Describe one rendered preview image and its placement."""

    canvas_node_identifier: int = Field(alias="node_id")
    output_port_name: str = Field(alias="port")
    output_frame_index: PortSlotIndex = Field(alias="frame")
    result_generation_identifier: ResourceIdentifierValue = Field(alias="generation")
    image_publication_kind: Literal["preview", "output"] = Field(alias="kind")
    original_pixel_dimensions: tuple[int, int] = Field(alias="original_size")
    source_pixel_dimensions: tuple[int, int] = Field(alias="source_size")
    render_region_bounds: tuple[int, int, int, int] = Field(alias="region")
    rendered_image_dimensions: tuple[int, int] = Field(alias="image_size")
    comparison_panel_name: str = Field(alias="panel")
    rendered_image_position: tuple[int, int] = Field(alias="position")


class PreviewRenderResult(WorkflowCallResult):
    """Return rendered preview images and effective display settings."""

    rendered_preview_images: list[RenderedPreviewImageRecord] = Field(default_factory=list, alias="images")
    applied_stretch_mode: str | None = Field(default=None, alias="stretch")
    applied_stretch_scope: str | None = Field(default=None, alias="stretch_scope")
    applied_scale_mode: str | None = Field(default=None, alias="scale")


class PublishedResultReference(ProtocolInputModel):
    """Reference one published result generation on a canvas node."""

    target_canvas_identifier: ResourceIdentifierValue = Field(alias="canvas_id")
    canvas_node_identifier: str = Field(pattern=r"^[0-9]+(?:\.[0-9]+)*$", alias="node_id")
    result_generation_identifier: ResourceIdentifierValue = Field(alias="generation")
    target_output_port_name: str = Field(min_length=1, alias="port")


type PixelCoordinateIndexValue = Annotated[int, Field(ge=0, le=MAX_JAVASCRIPT_SAFE_INTEGER)]


class NodeResultRenderRequest(ProtocolInputModel):
    """Describe a request to render an existing node result."""

    pyramid_level_index: Annotated[int, Field(ge=0, le=6)] = Field(default=0, alias="level")
    viewport_bounds_pixels: Annotated[list[PixelCoordinateIndexValue], Field(min_length=2, max_length=4)] | None = Field(
        default=None,
        alias="viewport",
    )
    source_result_reference: PublishedResultReference = Field(alias="source")
    baseline_result_reference: PublishedResultReference | None = Field(default=None, alias="baseline")
    stretch_correction_mode: Literal["none", "normal", "strong"] = Field(alias="mode")
    is_display_pair_linked: bool = Field(alias="linked")

    @model_validator(mode="after")
    def validate_canvas_reference(self) -> Self:
        """Keep optional baseline references on the source canvas."""
        if self.pyramid_level_index and (not self.viewport_bounds_pixels or len(self.viewport_bounds_pixels) != 4):
            raise ValueError("Pyramid tiles require a rectangle")
        if self.viewport_bounds_pixels and (len(self.viewport_bounds_pixels) == 3 or min(self.viewport_bounds_pixels[-2:]) <= 0):
            raise ValueError("Expected positive dimensions, optionally preceded by a pixel origin")
        if (
            self.baseline_result_reference is not None
            and self.baseline_result_reference.target_canvas_identifier != self.source_result_reference.target_canvas_identifier
        ):
            raise ValueError("Baseline must belong to the source canvas")
        return self
