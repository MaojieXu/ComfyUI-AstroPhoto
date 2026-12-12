"""Result identity during an Agent's preview comparison."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.errors import StorageError
from astrophoto.storage.manager import fingerprint, source_stat
from astrophoto_software.siril.previews import PreviewJob, PreviewService


def test_current_view_refuses_replaced_output(tmp_path):
    output = tmp_path / "result.fit"
    fits.writeto(output, np.full((32, 32), 0.1, dtype=np.float32))
    revision = tuple(fingerprint(source_stat(output)))
    job = PreviewJob("job", "owner", "asset", {}, state="ready", output=output,
                     preview_revisions={"output": revision})
    previews = PreviewService(None, None)
    try:
        previews.jobs[job.id] = previews.current[job.owner] = job
        geometry, data = previews.current_view(job.id, "full")
        assert geometry["width"] == 32 and data.startswith(b"\x89PNG")
        fits.writeto(output, np.full((32, 64), 0.9, dtype=np.float32), overwrite=True)
        with pytest.raises(StorageError, match="SOURCE_CHANGED"):
            previews.current_view(job.id, "full")
    finally:
        previews.shutdown()
