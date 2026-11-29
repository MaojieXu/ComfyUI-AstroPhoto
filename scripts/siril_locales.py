"""Sync native ComfyUI Chinese node and category messages with the Siril catalogue."""

import argparse
import json
from pathlib import Path

from extension.siril.command_presentation import GROUPS
from extension.siril.registry import NODE_DEFINITIONS

ROOT = Path(__file__).resolve().parents[1]
LOCALES = ROOT / "locales/zh"


def localized_definitions():
    return {definition.node_id: definition.locale for definition in NODE_DEFINITIONS}


def sync(check=False):
    path = LOCALES / "nodeDefs.json"
    source = json.loads(path.read_text(encoding="utf-8"))
    nodes = localized_definitions()
    other = {key: value for key, value in source.items() if not key.startswith("AstroPhotoSiril") and key != "AstroPhotoBadPixelMapSource"}
    categories = {"Siril": "Siril"}
    for category, (zh, _) in GROUPS.items():
        segments = (segment.replace(".", "_") for segment in category.split("/"))
        categories.update(zip(segments, zh.split("/"), strict=True))
    expected = {**other, **nodes}
    if check and source != expected:
        return False
    if not check:
        path.write_text(json.dumps(expected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for locale in ("en", "zh"):
        categories_path = LOCALES.parent / locale / "main.json"
        main = json.loads(categories_path.read_text(encoding="utf-8"))
        labels = {key: key if locale == "en" else label for key, label in categories.items()}
        existing = main.get("nodeCategories", {})
        for obsolete in ("01 Files and Sequences", "02 Calibration and Bad Pixels", "03 Registration and Stacking"):
            existing.pop(obsolete, None)
        if check:
            if any(existing.get(key) != value for key, value in labels.items()):
                return False
        else:
            main["nodeCategories"] = {**existing, **labels}
            categories_path.write_text(json.dumps(main, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if not sync(parser.parse_args().check):
        raise SystemExit("Run python -m scripts.siril_locales to refresh the native locale resources")
