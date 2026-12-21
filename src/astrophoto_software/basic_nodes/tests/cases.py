"""Independent expected controls and auxiliary outputs."""

DEFAULTS = {
    "AstroPhotoStarAlignment": (50, 5., 5),
    "AstroPhotoMedianStack": (),
    "AstroPhotoSigmaClippingStack": (3., 3., 5),
    "AstroPhotoBackgroundExtraction": (12, 8, 2, 2.5, 1., True, None),
    "AstroPhotoLinearStretch": (0., 1.),
    "AstroPhotoAsinhStretch": (10., 0., 0.5),
    "AstroPhotoLogStretch": (10.,),
    "AstroPhotoGammaStretch": (2.2,),
    "AstroPhotoColorBalance": (1., 1., 1.),
    "AstroPhotoSaturation": (1.,),
    "AstroPhotoContrast": (1., 0.5),
    "AstroPhotoGaussianDenoise": (1.5, 0.5),
    "AstroPhotoMedianDenoise": (1, 0.5),
    "AstroPhotoBilateralDenoise": (0.05, 2., 0.5),
    "AstroPhotoUnsharpMask": (2., 1., 0.),
}
AUX = {"AstroPhotoBackgroundExtraction": "background", "AstroPhotoStarAlignment": "mask", "AstroPhotoSigmaClippingStack": "rejection_map"}
BATCH = [name for name in DEFAULTS if not name.endswith("Stack")]
ALL = [*DEFAULTS, *(name + "Batch" for name in BATCH)]

SINGLE_FRAME = ("AstroPhotoLinearStretch", "AstroPhotoStarAlignment", "AstroPhotoBackgroundExtraction")
SCALED_PREVIEWS = {
    "AstroPhotoLinearStretch", "AstroPhotoColorBalance", "AstroPhotoStarAlignment", "AstroPhotoStarAlignmentBatch",
    "AstroPhotoBackgroundExtractionBatch", "AstroPhotoSigmaClippingStack",
}
