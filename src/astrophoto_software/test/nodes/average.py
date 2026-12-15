"""Compute a single mean image from every FITS frame delivered by the upstream directory."""

from pathlib import Path

from astrophoto.assets.fits import SUFFIXES
from astrophoto.workflow import Input, NodeDefinition, Output, Preview

from . import CATEGORY


def average(env, folder: str, destination: str, checkpoint) -> None:
    """Accumulate in double precision without holding the entire sequence in memory."""
    frames = sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in SUFFIXES and p.is_file())
    if not frames:
        raise ValueError(f"Average found no FITS frames in {folder}")
    total = None
    for frame in frames:
        checkpoint()
        pixels, metadata = env.load(str(frame))
        if total is None:
            total = pixels.astype("float64")
            header = metadata
        elif total.shape != pixels.shape:
            raise ValueError(f"Average expected {total.shape}, got {pixels.shape} in {frame.name}")
        else:
            total += pixels
    env.save((total / len(frames)).astype("float32"), header, destination)


frames = Input("frames", "FOLDER_PATH", preview=True, display_name="Frames")
result = Output("result", "IMAGE_PATH", generated=True, preview=True)
NODE = NodeDefinition(
    category=CATEGORY, require_same_size=True,
    node_id="TestAverage", display_name="Average", inputs=(frames,), outputs=(result,),
    components=(Preview(frames, result, default=result),),
    backend=lambda ctx: average(ctx.env, ctx[frames], ctx.output_path(result), ctx.checkpoint),
)
