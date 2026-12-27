"""Run isolated public or Software pytest groups from the repository root."""

import argparse
import subprocess
import sys

BUSINESS = tuple(f"tests/integration/{name}" for name in ("services", "host", "mcp", "runtime"))
SOFTWARE = {
    "basic_nodes": (
        "src/astrophoto_software/basic_nodes/tests",
        "--ignore=src/astrophoto_software/basic_nodes/tests/performance",
    ),
    "siril": (
        "src/astrophoto_software/siril/tests",
        "--ignore=src/astrophoto_software/siril/tests/performance",
    ),
    "core_nodes": ("src/astrophoto_software/core_nodes/tests",),
    "pixinsight": ("src/astrophoto_software/pixinsight/tests",),
}


def selection(group: str) -> list[str]:
    """Return independent pytest paths for one public or Software suite."""
    if group in SOFTWARE:
        return list(SOFTWARE[group])
    if group == "business":
        return list(BUSINESS)
    if group == "core":
        return ["tests", *(f"--ignore={path}" for path in BUSINESS)]
    return ["tests"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=("all", "core", "business", *SOFTWARE))
    args, options = parser.parse_known_args()
    sys.exit(subprocess.call([sys.executable, "-m", "pytest", *selection(args.group), "-q", "-ra", *options]))
