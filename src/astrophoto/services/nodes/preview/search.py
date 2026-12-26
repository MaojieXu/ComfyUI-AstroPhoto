"""Replay visual choices on an integer grid without retaining trial images."""

from itertools import product

from ....schemas.node_preview import SEARCH_ROUND_CANDIDATE_COUNT, ParameterSearchOptions

type SearchGridPair = tuple[int, int]

_SEARCH_REPLAY_SEED = 42
_SHADOWS_GRID_TENTHS = range(-60, -4)
_BACKGROUND_GRID_HUNDREDTHS = range(10, 46)
_SHADOWS_GRID_SCALE = 10
_BACKGROUND_GRID_SCALE = 100
_SHADOWS_STEP_SPAN = len(_SHADOWS_GRID_TENTHS) - 1
_BACKGROUND_STEP_SPAN = len(_BACKGROUND_GRID_HUNDREDTHS) - 1


def _convert_to_grid_point(shadows_clip_value: float, target_background_value: float) -> SearchGridPair:
    """Round both controls onto the same grid used for replay and collision detection."""
    return round(shadows_clip_value * _SHADOWS_GRID_SCALE), round(target_background_value * _BACKGROUND_GRID_SCALE)


def generate_parameter_candidates(
    parameter_search_request: ParameterSearchOptions,
    initial_shadows_clip: float,
    initial_target_background_value: float,
) -> list[dict[str, float | int | bool]]:
    """Generate deterministic preview parameter combinations for both visual controls.

    Args:
        parameter_search_request: Requested leader and finalist indexes.
        initial_shadows_clip: Current shadows-clip parameter value.
        initial_target_background_value: Current background-target parameter value.

    Returns:
        Ordered parameter mappings containing tenths of shadows clip and hundredths of background target.
    """
    from scipy.stats import qmc

    candidate_grid_points = list(product(_SHADOWS_GRID_TENTHS, _BACKGROUND_GRID_HUNDREDTHS))
    visited_grid_points = {_convert_to_grid_point(initial_shadows_clip, initial_target_background_value)}
    candidate_history_points: list[SearchGridPair] = []

    def measure_grid_distance(first_grid_point: SearchGridPair, second_grid_point: SearchGridPair) -> int:
        """Rank squared normalized distances using a common denominator to preserve exact ties."""
        return ((first_grid_point[0] - second_grid_point[0]) * _BACKGROUND_STEP_SPAN) ** 2 + (
            (first_grid_point[1] - second_grid_point[1]) * _SHADOWS_STEP_SPAN
        ) ** 2

    def record_candidate_point(candidate_grid_point: SearchGridPair) -> None:
        """Record one valid unvisited point, repairing collisions to the nearest grid point.

        Args:
            candidate_grid_point: Requested integer grid coordinate.
        """
        shadows_clip_tenths, target_background_hundredths = candidate_grid_point
        if (
            candidate_grid_point in visited_grid_points
            or shadows_clip_tenths not in _SHADOWS_GRID_TENTHS
            or target_background_hundredths not in _BACKGROUND_GRID_HUNDREDTHS
        ):
            candidate_grid_point = min(
                (available_grid_point for available_grid_point in candidate_grid_points if available_grid_point not in visited_grid_points),
                key=lambda available_grid_point: measure_grid_distance(available_grid_point, candidate_grid_point),
            )
        candidate_history_points.append(candidate_grid_point)
        visited_grid_points.add(candidate_grid_point)

    def record_grid_neighbors(anchor_history_index: int, candidate_grid_offsets: list[SearchGridPair]) -> None:
        """Record neighbors around a previously accepted history point.

        Args:
            anchor_history_index: One-based history index whose point owns the neighborhood.
            candidate_grid_offsets: Relative grid offsets applied to the anchor point.
        """
        anchor_shadows_tenths, anchor_background_hundredths = candidate_history_points[anchor_history_index - 1]
        for shadows_step_offset, background_step_offset in candidate_grid_offsets:
            record_candidate_point((anchor_shadows_tenths + shadows_step_offset, anchor_background_hundredths + background_step_offset))

    latin_hypercube_sampler = qmc.LatinHypercube(d=2, optimization="random-cd", seed=_SEARCH_REPLAY_SEED)
    for sampled_shadows_clip, sampled_background_target in qmc.scale(
        latin_hypercube_sampler.random(n=SEARCH_ROUND_CANDIDATE_COUNT),
        [_SHADOWS_GRID_TENTHS[0] / _SHADOWS_GRID_SCALE, _BACKGROUND_GRID_HUNDREDTHS[0] / _BACKGROUND_GRID_SCALE],
        [_SHADOWS_GRID_TENTHS[-1] / _SHADOWS_GRID_SCALE, _BACKGROUND_GRID_HUNDREDTHS[-1] / _BACKGROUND_GRID_SCALE],
    ):
        record_candidate_point(_convert_to_grid_point(sampled_shadows_clip, sampled_background_target))

    if parameter_search_request.leader_candidate_indices:
        best_leader_index, runner_up_leader_index = parameter_search_request.leader_candidate_indices
        record_grid_neighbors(best_leader_index, [(5, 0), (-5, 0), (3, 4), (-3, 4), (3, -4), (-3, -4)])
        record_grid_neighbors(runner_up_leader_index, [(5, 0), (-3, 4), (-3, -4)])
        record_candidate_point(
            max(
                candidate_grid_points,
                key=lambda available_grid_point: min(
                    measure_grid_distance(available_grid_point, previously_visited_point)
                    for previously_visited_point in visited_grid_points
                ),
            )
        )

    if parameter_search_request.finalist_candidate_indices:
        best_finalist_index, runner_up_finalist_index = parameter_search_request.finalist_candidate_indices
        record_grid_neighbors(
            best_finalist_index,
            [
                (shadows_step_offset, background_step_offset)
                for shadows_step_offset, background_step_offset in product(range(-1, 2), repeat=2)
                if shadows_step_offset or background_step_offset
            ],
        )
        # Continue from runner-up towards the winner, preserving the dominant axis.
        winner_shadows_tenths, winner_background_hundredths = candidate_history_points[best_finalist_index - 1]
        runner_up_shadows_tenths, runner_up_background_hundredths = candidate_history_points[runner_up_finalist_index - 1]
        shadows_step_delta = winner_shadows_tenths - runner_up_shadows_tenths
        background_step_delta = winner_background_hundredths - runner_up_background_hundredths
        dominant_axis_span = max(abs(shadows_step_delta), abs(background_step_delta))
        record_grid_neighbors(
            best_finalist_index,
            [
                (
                    round(expansion_step_count * shadows_step_delta / dominant_axis_span),
                    round(expansion_step_count * background_step_delta / dominant_axis_span),
                )
                for expansion_step_count in (2, 3)
            ],
        )

    return [
        {
            "shadowsclip": shadows_clip_tenths / _SHADOWS_GRID_SCALE,
            "targetbg": target_background_hundredths / _BACKGROUND_GRID_SCALE,
        }
        for shadows_clip_tenths, target_background_hundredths in candidate_history_points
    ]
