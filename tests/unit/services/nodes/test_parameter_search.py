"""Verify deterministic candidate search for native IMAGE parameter controls."""

import pytest
from pydantic import ValidationError

from astrophoto.schemas.node_preview import ParameterComparisonRequest, ParameterSearchOptions
from astrophoto.services.nodes.preview.search import generate_parameter_candidates


def test_parameter_search_replays_deterministic_grid_and_repairs_boundaries():
    """Replay fixed seed choices and compare boundary repairs across rounds."""

    def collect_candidate_points(**requested_search_options):
        """Return the newest ten grid points from one requested search round.

        Args:
            requested_search_options: Optional leader and finalist fields for this round.
        """
        generated_candidate_history = generate_parameter_candidates(
            ParameterSearchOptions(**requested_search_options), -2.8, 0.25
        )
        assert len(generated_candidate_history) == 10 * (len(requested_search_options) + 1)
        return [
            (
                candidate_parameter_record["shadowsclip"],
                candidate_parameter_record["targetbg"],
            )
            for candidate_parameter_record in generated_candidate_history[-10:]
        ]

    initial_candidate_points = collect_candidate_points()
    assert initial_candidate_points == collect_candidate_points()
    leader_candidate_points = collect_candidate_points(leaders=[1, 2])
    for winning_variant_index in (1, 11, 20):
        finalist_candidate_points = collect_candidate_points(leaders=[1, 2], finalists=[winning_variant_index, 3])
        combined_candidate_points = initial_candidate_points + leader_candidate_points + finalist_candidate_points
        assert len(set(combined_candidate_points + [(-2.8, 0.25)])) == 31
        assert all(
            -6 <= shadows_clip_value <= -0.5
            and 0.1 <= background_target_value <= 0.45
            and shadows_clip_value == round(shadows_clip_value, 1)
            and background_target_value == round(background_target_value, 2)
            for shadows_clip_value, background_target_value in combined_candidate_points
        )
        (
            anchor_shadows_clip_value,
            anchor_background_target_value,
        ) = combined_candidate_points[winning_variant_index - 1]
        for shadows_grid_offset in (-1, 0, 1):
            for background_grid_offset in (-1, 0, 1):
                repaired_candidate_point = (
                    round(anchor_shadows_clip_value + shadows_grid_offset / 10, 1),
                    round(
                        anchor_background_target_value + background_grid_offset / 100,
                        2,
                    ),
                )
                if (
                    -6 <= repaired_candidate_point[0] <= -0.5
                    and 0.1 <= repaired_candidate_point[1] <= 0.45
                    and repaired_candidate_point not in combined_candidate_points[:20] + [(-2.8, 0.25)]
                ):
                    assert repaired_candidate_point in finalist_candidate_points[:8]


@pytest.mark.parametrize(
    "comparison_parameter_payload",
    [
        {},
        {"search": {}, "variants": [{"gain": 1}]},
        {"search": {"leaders": [1, 2]}},
        {"search": {"leaders": [3, 3]}, "expected_generation": 1},
        {"search": {"leaders": [11, 2]}, "expected_generation": 1},
        {"search": {"finalists": [2, 3]}, "expected_generation": 1},
    ],
)
def test_compare_parameters_rejects_missing_or_inconsistent_selection(
    comparison_parameter_payload,
):
    """Reject comparison requests with missing, duplicate, or unanchored selections."""
    with pytest.raises(ValidationError):
        ParameterComparisonRequest(
            canvas_id=1,
            node_id=2,
            **comparison_parameter_payload,
        )
