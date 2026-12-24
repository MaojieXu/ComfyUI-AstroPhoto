"""Exercise a real grayscale primary HDU through one live CLI session."""

import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from astropy.io import fits

from astrophoto_software.siril.adapter.driver import SirilDriver
from astrophoto_software.siril.adapter.image_bridge import bridge


def main():
    image = fits.getdata(Path(sys.argv[1]), ext=0).astype(np.float32)[None, ..., None]
    source = image.copy()
    first = None
    try:
        for bg in (None, 0.25, 0.35, 0.25):
            result = bridge.run(Path(sys.argv[2]), image, shadowsclip=-2.8, targetbg=bg, linked=True, cancel=lambda: None, timeout=25)
            trace = bridge.trace
            print(
                json.dumps(
                    dict(
                        trace, bg=bg, elapsed_ms=(trace["end"] - trace["start"]) / 1e6, shape=result.shape, median=float(np.median(result))
                    )
                ),
                flush=True,
            )
            np.testing.assert_array_equal(image, source)
            if bg is None:
                np.testing.assert_array_equal(result, image)
                pid = trace["pid"]
            else:
                assert trace["pid"] == pid
                assert not np.array_equal(result, image)
                if first is None:
                    first = result
                elif bg == 0.35:
                    assert not np.array_equal(result, first)
                else:
                    np.testing.assert_array_equal(result, first)

        def interrupt():
            if "send" in bridge.trace and bridge.seq == 5:
                raise InterruptedError

        try:
            bridge.run(Path(sys.argv[2]), image, shadowsclip=-2.8, targetbg=0.35, linked=True, cancel=interrupt)
        except InterruptedError:
            assert bridge.cli is None
        else:
            raise AssertionError("Expected cancellation")
        retry = bridge.run(Path(sys.argv[2]), image, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None)
        np.testing.assert_array_equal(first, retry)
        print("recovered", pid, bridge.trace["pid"])
        bridge.close()
        with tempfile.TemporaryDirectory() as tmp:
            reference = Path(tmp) / "reference.fit"
            SirilDriver(Path(sys.argv[2])).autostretch(
                Path(sys.argv[1]), reference, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None
            )
            expected = fits.getdata(reference, ext=0, memmap=False)
            print("reference", expected.shape, np.max(np.abs(expected - first[0, :, :, 0])))
            np.testing.assert_allclose(expected, first[0, :, :, 0], atol=1e-6, rtol=1e-6)
    except Exception:
        if bridge.cli:
            print(list(bridge.cli._lines.queue)[-12:], file=sys.stderr)
        raise
    finally:
        bridge.close()


if __name__ == "__main__":
    main()
