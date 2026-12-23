"""Isolated Siril format capability checks on a small asymmetric frame."""

import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import tifffile
from astropy.io import fits


def write_xisf(path, planes):
    import struct

    channels, height, width = planes.shape
    xml = (
        f'<xisf version="1.0" xmlns="http://www.pixinsight.com/xisf">'
        f'<Image geometry="{width}:{height}:{channels}" sampleFormat="Float32" colorSpace="RGB" '
        f'pixelStorage="Planar" bounds="0:1" location="attachment:4096:{planes.nbytes}"/></xisf>'
    ).encode()
    with path.open("xb") as stream:
        stream.write((b"XISF0100" + struct.pack("<II", len(xml), 0) + xml).ljust(4096, b"\0"))
        np.ascontiguousarray(planes, dtype="<f4").tofile(stream)


def check(root):
    a = np.random.default_rng(42).random((3, 40, 60), dtype=np.float32)
    a[0, 0, :2] = [-0.1, 1.2]
    fits.writeto(root / "src.fit", a)
    tifffile.imwrite(root / "src.tif", a.transpose(1, 2, 0), photometric="rgb", metadata=None)
    write_xisf(root / "src.xisf", a)
    config = root / "siril.ini"
    config.write_text("[core]\nforce_16bit=false\n")
    env = os.environ.copy()
    for name in ("TEMP", "TMP", "APPDATA", "USERPROFILE", "HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
        env[name] = str(root)
    for ext in ("fit", "tif", "xisf"):
        script = root / "check.ssf"
        script.write_text(f"requires 1.4.0\nload src.{ext}\nsave from{ext}\nsavetif32 to{ext}\nclose\n")
        p = subprocess.run(
            [r"C:\Program Files\Siril\bin\siril-cli.exe", "--offline", "--initfile", str(config), "-s", str(script)],
            env=env,
            cwd=root,
            capture_output=True,
            timeout=20,
        )
        if p.returncode:
            print(ext, p.stdout[-450:], p.stderr[-350:])
            continue
        x = fits.getdata(next(root.glob(f"from{ext}.fit*")))
        y = tifffile.memmap(root / f"to{ext}.tif", mode="r")
        for k, b in (("read", x), ("roundtrip", y.transpose(2, 0, 1))):
            print(ext, k, b.shape, b.dtype, b.min(), b.max(), [np.count_nonzero(v != a) for v in (b, b[:, ::-1])])
        del y, b
    script.write_text("requires 1.4.0\nload src.fit\nsavejxl probe -quality=10.0\nload probe.jxl\nsave fromjxl\nclose\n")
    p = subprocess.run(
        [r"C:\Program Files\Siril\bin\siril-cli.exe", "--offline", "--initfile", str(config), "-s", str(script)],
        env=env,
        cwd=root,
        capture_output=True,
        timeout=20,
    )
    if p.returncode:
        print("jxl", p.stdout[-450:], p.stderr[-350:])
    else:
        j = fits.getdata(next(root.glob("fromjxl.fit*")))
        print("jxl", j.dtype, j.min(), j.max(), [np.count_nonzero(v != a) for v in (j, j[:, ::-1])])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[5] / ".artifact/temp") as folder:
        check(Path(folder))
