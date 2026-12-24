"""Replay visual choices on an integer grid without retaining trial images."""

from itertools import product

from ....schemas.node_preview import ParameterSearch

type Point = tuple[int, int]


def candidates(search: ParameterSearch, shadowsclip: float, targetbg: float) -> list[dict[str, float | int | bool]]:
    """Generate candidate parameter combinations for a preview comparison."""
    from scipy.stats import qmc

    grid = list(product(range(-60, -4), range(10, 46)))
    seen = {(round(shadowsclip * 10), round(targetbg * 100))}
    history: list[Point] = []

    def distance(a: Point, b: Point) -> int:
        return ((a[0] - b[0]) * 35) ** 2 + ((a[1] - b[1]) * 55) ** 2

    def take(point: Point):
        x, y = point
        if point in seen or not (-60 <= x <= -5 and 10 <= y <= 45):
            point = min((p for p in grid if p not in seen), key=lambda p: distance(p, point))
        history.append(point)
        seen.add(point)

    def around(index: int, offsets: list[Point]):
        x, y = history[index - 1]
        for dx, dy in offsets:
            take((x + dx, y + dy))

    sampler = qmc.LatinHypercube(d=2, optimization="random-cd", seed=42)
    for x, y in qmc.scale(sampler.random(n=10), [-6.0, 0.10], [-0.5, 0.45]):
        take((round(x * 10), round(y * 100)))

    if search.leaders:
        best, second = search.leaders
        around(best, [(5, 0), (-5, 0), (3, 4), (-3, 4), (3, -4), (-3, -4)])
        around(second, [(5, 0), (-3, 4), (-3, -4)])
        take(max(grid, key=lambda p: min(distance(p, other) for other in seen)))

    if search.finalists:
        best, second = search.finalists
        around(best, [(x, y) for x, y in product(range(-1, 2), repeat=2) if x or y])
        # Continue from runner-up towards the winner, preserving the dominant axis.
        x, y = history[best - 1]
        u, v = history[second - 1]
        scale = max(abs(x - u), abs(y - v))
        around(best, [(round(k * (x - u) / scale), round(k * (y - v) / scale)) for k in (2, 3)])

    return [{"shadowsclip": x / 10, "targetbg": y / 100} for x, y in history]
