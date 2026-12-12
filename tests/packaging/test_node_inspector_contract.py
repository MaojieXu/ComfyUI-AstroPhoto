"""Keep the detail-window declaration and the frontend renderers in step."""

from pathlib import Path
import re

from astrophoto.workflow.preview.definition import INSPECTOR_ANALYSIS, INSPECTOR_PARAMETERS

ROOT = Path(__file__).resolve().parents[2]
PREVIEW = ROOT / "src/frontend/src/node_components/preview"


def _frontend_kinds(filename, constant):
    text = (PREVIEW / filename).read_text(encoding="utf-8")
    match = re.search(rf"export const {constant} = \[(.*?)\] as const;", text, re.S)
    assert match, f"{constant} must stay an exported literal array"
    return {item.strip().strip("'\"") for item in match.group(1).split(",") if item.strip()}


def test_analysis_and_parameter_kinds_match_the_frontend_renderers():
    assert _frontend_kinds("inspectorSections.ts", "ANALYSIS_KINDS") == set(INSPECTOR_ANALYSIS)
    assert _frontend_kinds("previewParameters.tsx", "PARAMETER_KINDS") == set(INSPECTOR_PARAMETERS)
