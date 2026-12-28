"""Register the supported GraXpert frame operations."""

from .nodes.background.ai_background_extraction import AI_BACKGROUND_EXTRACTION_NODE_DEFINITION
from .nodes.background.sample_free_background_extraction import SAMPLE_FREE_BACKGROUND_EXTRACTION_NODE_DEFINITION
from .nodes.background.sampled_background_extraction import SAMPLED_BACKGROUND_EXTRACTION_NODE_DEFINITION
from .nodes.noise.ai_denoising import AI_DENOISING_NODE_DEFINITION

GRAXPERT_NODE_DEFINITIONS = (
    AI_BACKGROUND_EXTRACTION_NODE_DEFINITION,
    SAMPLE_FREE_BACKGROUND_EXTRACTION_NODE_DEFINITION,
    SAMPLED_BACKGROUND_EXTRACTION_NODE_DEFINITION,
    AI_DENOISING_NODE_DEFINITION,
)
