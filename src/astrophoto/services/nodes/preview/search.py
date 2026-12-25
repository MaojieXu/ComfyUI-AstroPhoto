"""Replay visual choices on an integer grid without retaining trial images."""

from itertools import product

from ....schemas.node_preview import ParameterSearchOptions

type SearchGridPair = tuple[int, int]


def generate_parameter_candidates(
    parameter_search_request: ParameterSearchOptions,
    initial_shadowsclip_value: float,
    initial_target_background_value: float,
) -> list[dict[str, float | int | bool]]:
    """Generate deterministic preview parameter combinations for both visual controls.

    Args:
        parameter_search_request: Requested leader and finalist indexes.
        initial_shadowsclip_value: Current shadows-clip parameter value.
        initial_target_background_value: Current background-target parameter value.

    Returns:
        Ordered parameter mappings containing tenths of shadows clip and hundredths of background target.
    """
    from scipy.stats import qmc

    candidate_grid_points = list(product(range(-60, -4), range(10, 46)))
    visited_grid_points = {(round(initial_shadowsclip_value * 10), round(initial_target_background_value * 100))}
    candidate_history_points: list[SearchGridPair] = []

    def measure_grid_distance(first_grid_point: SearchGridPair, second_grid_point: SearchGridPair) -> int:
        """Return the anisotropic integer-grid distance between two candidate points."""
        return ((first_grid_point[0] - second_grid_point[0]) * 35) ** 2 + ((first_grid_point[1] - second_grid_point[1]) * 55) ** 2

    def record_candidate_point(candidate_grid_point: SearchGridPair) -> None:
        """Record one valid unvisited point, repairing collisions to the nearest grid point.

        Args:
            candidate_grid_point: Requested integer grid coordinate.
        """
        shadows_axis_value, background_axis_value = candidate_grid_point
        if candidate_grid_point in visited_grid_points or not (-60 <= shadows_axis_value <= -5 and 10 <= background_axis_value <= 45):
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
        anchor_shadows_value, anchor_background_value = candidate_history_points[anchor_history_index - 1]
        for shadows_index_offset, background_index_offset in candidate_grid_offsets:
            record_candidate_point((anchor_shadows_value + shadows_index_offset, anchor_background_value + background_index_offset))

    latin_hypercube_sampler = qmc.LatinHypercube(d=2, optimization="random-cd", seed=42)
    for normalized_x_value, normalized_y_value in qmc.scale(latin_hypercube_sampler.random(n=10), [-6.0, 0.10], [-0.5, 0.45]):
        record_candidate_point((round(normalized_x_value * 10), round(normalized_y_value * 100)))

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
                (horizontal_grid_offset, vertical_grid_offset)
                for horizontal_grid_offset, vertical_grid_offset in product(range(-1, 2), repeat=2)
                if horizontal_grid_offset or vertical_grid_offset
            ],
        )
        # Continue from runner-up towards the winner, preserving the dominant axis.
        winner_x_value, winner_y_value = candidate_history_points[best_finalist_index - 1]
        runner_up_x_value, runner_up_y_value = candidate_history_points[runner_up_finalist_index - 1]
        dominant_axis_span = max(abs(winner_x_value - runner_up_x_value), abs(winner_y_value - runner_up_y_value))
        record_grid_neighbors(
            best_finalist_index,
            [
                (
                    round(expansion_step_ratio * (winner_x_value - runner_up_x_value) / dominant_axis_span),
                    round(expansion_step_ratio * (winner_y_value - runner_up_y_value) / dominant_axis_span),
                )
                for expansion_step_ratio in (2, 3)
            ],
        )

    return [
        {"shadowsclip": shadows_axis_value / 10, "targetbg": background_axis_value / 100}
        for shadows_axis_value, background_axis_value in candidate_history_points
    ]
