"""Visual search contracts for the native IMAGE Demo."""

import pytest
from pydantic import ValidationError

from astrophoto.schemas.node_preview import CompareParameters, ParameterSearch
from astrophoto.services.nodes.preview.search import candidates


def test_deterministic_search_and_boundary_repair():
    def sample(**kwargs):
        history = candidates(ParameterSearch(**kwargs), -2.8, 0.25)
        assert len(history) == 10 * (len(kwargs) + 1)
        return [(p["shadowsclip"], p["targetbg"]) for p in history[-10:]]

    first = sample()
    assert first == sample()
    second = sample(leaders=[1, 2])
    for winner in (1, 11, 20):
        third = sample(leaders=[1, 2], finalists=[winner, 3])
        points = first + second + third
        assert len(set(points + [(-2.8, 0.25)])) == 31
        assert all(-6 <= x <= -0.5 and 0.1 <= y <= 0.45 and x == round(x, 1) and y == round(y, 2) for x, y in points)
        x, y = points[winner - 1]
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                p = round(x + dx / 10, 1), round(y + dy / 100, 2)
                if -6 <= p[0] <= -0.5 and 0.1 <= p[1] <= 0.45 and p not in points[:20] + [(-2.8, 0.25)]:
                    assert p in third[:8]


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"search": {}, "variants": [{"gain": 1}]},
        {"search": {"leaders": [1, 2]}},
        {"search": {"leaders": [3, 3]}, "expected_generation": 1},
        {"search": {"leaders": [11, 2]}, "expected_generation": 1},
        {"search": {"finalists": [2, 3]}, "expected_generation": 1},
    ],
)
def test_invalid_round(args):
    with pytest.raises(ValidationError):
        CompareParameters(canvas_id=1, node_id=2, **args)
