"""Run the public Siril node contract checks and one node's focused tests."""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from astrophoto_software.siril.registry import NODE_DEFINITIONS
BACKEND = {
    "grey_flat": "grey_flat",
    "fix_xtrans": "special_calibration",
    "binxy": "binxy",
    "flip": "flip_image",
    "rotate": "rotate_image",
    "rmgreen": "green_reduction",
    "calibration": "calibration",
    "bad_pixel_repair": "bad_pixel or cfa_cosmetic",
    "register": "registration",
    "stack": "stacking",
    "autostretch": "preview or formal_run",
}
FRONTEND = {
    "crop": ("tests/widgets/cropRegion.test.ts", "tests/components/RunFileNode.test.ts"),
    "stack": ("tests/components/RunFileNode.test.ts",),
    "autostretch": ("tests/components/ScientificNodes.test.ts",),
}

NODE_TESTS = {
    "asinh": "asinh", "autoghs": "auto_ghs", "clahe": "clahe", "ght": "ght",
    "mtf": "midtones", "linear_match": "linear_match", "linstretch": "linear_stretch",
    "modasinh": "modasinh", "neg": "invert", "denoise": "denoise",
    "epf": "edge_preserving", "fixbanding": "banding", "fmedian": "median_filter",
    "unpurple": "purple_reduction", "gauss": "gaussian_blur", "extract": "wavelet_extract",
    "wavelet": "wavelet_adjust", "rgradient": "rgradient", "unsharp": "unsharp",
    "wiener": "wiener", "sb": "split_bregman", "makepsf": "psf_generation", "rl": "richardson_lucy",
    "starnet": "star_separation", "synthstar": "synthstar", "unclipstars": "unclip_stars",
    "background_statistics": "background_statistics", "cdg": "center_of_gravity", "entropy": "entropy",
    "star_psf": "star_psf", "iadd": "arithmetic", "addwcs": "wcs_edit", "platesolve": "platesolving",
    "light_curve": "light_curve", "fftd": "fourier", "fill": "region_fill", "limit": "pixel_limits",
    "nozero": "replace_nonpositive", "thresh": "pixel_thresholds", "save": "image_export",
    "split_cfa": "frame_identity", "merge_cfa": "frame_identity", "spcc": "spcc", "ccm": "ccm",
    "split": "color_split",
}


def run(*command):
    subprocess.run(command, cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("node", choices=sorted(definition.describe()["id"] for definition in NODE_DEFINITIONS))
    args = parser.parse_args()
    run(sys.executable, "-m", "scripts.node_locales", "--check")
    artifacts = ROOT / ".artifact"
    artifacts.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="node-check-", dir=artifacts) as work:
        base = Path(work)
        run(sys.executable, "-m", "pytest", "-q", "--basetemp", str(base / "contracts"),
            "tests/nodes/test_registration.py", "tests/integration/test_siril_api.py")
        if args.node in NODE_TESTS:
            tests = [f"tests/backend/test_siril_{NODE_TESTS[args.node]}.py"]
        elif args.node == "rgbcomp":
            tests = ["tests/nodes/test_rgb_composition.py"]
        elif args.node == "rmgreen":
            tests = ["tests/backend/test_siril_green_reduction.py"]
        elif args.node == "pcc":
            tests = ["tests/backend/test_siril_pcc.py"]
        elif args.node == "background":
            tests = ["tests/nodes/test_background.py"]
        elif args.node == "resample":
            tests = ["tests/backend/test_siril_resampling.py"]
        elif args.node in {"extract_green", "extract_ha", "extract_haoiii"}:
            tests = ["tests/nodes/test_cfa_extraction.py"]
        elif args.node == "crop":
            tests = ["tests/backend/test_siril_crop.py"]
        else:
            tests = ["tests/backend/test_siril.py", "-k", BACKEND.get(args.node, args.node)]
        run(sys.executable, "-m", "pytest", "-q", "--basetemp", str(base / "behavior"), *tests)
    if frontend := FRONTEND.get(args.node):
        pnpm = shutil.which("pnpm")
        if pnpm is None:
            parser.error("pnpm is required to check this node's frontend")
        run(pnpm, "-C", "src/frontend", "exec", "vitest", "run", *frontend)


if __name__ == "__main__":
    main()
