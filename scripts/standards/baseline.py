"""Match exact legacy findings without exempting files or line numbers."""

import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

from .diagnostics import Diagnostic

PILOT = ("src/astrophoto/core/", "tests/unit/core/", "tests/integration/core/")
BASELINE = Path("scripts/standards/baseline.json")


def finding_signature(finding: Diagnostic) -> str:
    """Keep a finding stable across comments, formatting and unrelated edits."""
    payload = "\0".join([finding.rule, finding.symbol, finding.message])
    return sha256(payload.encode("utf-8")).hexdigest()[:20]


def remaining_findings(findings, legacy):
    """Consume exact multiplicities, never permitting a Core exception."""
    counts = {path: Counter(tokens) for path, tokens in legacy.items()}
    for finding in findings:
        previous = counts.get(finding.path)
        signature = finding_signature(finding)
        if previous and not finding.path.startswith(PILOT) and previous[signature]:
            previous[signature] -= 1
        else:
            yield finding


def read_legacy_signatures(root):
    """Fail closed on malformed entries or attempts to add pilot exceptions."""
    baseline = json.loads((root / BASELINE).read_text(encoding="utf-8"))
    if not isinstance(baseline, dict) or any(
        path.startswith(PILOT)
        or not isinstance(items, list)
        or not all(isinstance(token, str) and re.fullmatch("[0-9a-f]{20}", token) for token in items)
        for path, items in baseline.items()
    ):
        raise ValueError("Invalid baseline or forbidden Core exception")
    return baseline
