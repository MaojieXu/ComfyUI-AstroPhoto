"""Run one of two complementary pytest partitions from the repository root."""

import argparse
import subprocess
import sys

BUSINESS = tuple(f"tests/integration/{name}" for name in ("services", "host", "mcp", "runtime"))


def selection(group: str) -> list[str]:
    if group == "business":
        return list(BUSINESS)
    if group == "core":
        return ["tests", *(f"--ignore={path}" for path in BUSINESS)]
    return ["tests"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=("all", "core", "business"))
    args, options = parser.parse_known_args()
    sys.exit(subprocess.call([sys.executable, "-m", "pytest", *selection(args.group), "-q", "-ra", *options]))
