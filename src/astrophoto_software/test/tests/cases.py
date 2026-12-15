"""Independent expected controls and auxiliary outputs."""

DEFAULTS = {
    "TestStarAlignment": (50, 5., 5),
    "TestMedianStack": (),
    "TestSigmaClippingStack": (3., 3., 5),
    "TestBackgroundExtraction": (12, 8, 2, 2.5, 1., True, None),
    "TestLinearStretch": (0., 1.),
    "TestAsinhStretch": (10.,),
    "TestLogStretch": (10.,),
    "TestGammaStretch": (2.2,),
    "TestColorBalance": (1., 1., 1.),
    "TestSaturation": (1.,),
    "TestContrast": (1., 0.5),
    "TestGaussianDenoise": (1.5, 0.5),
    "TestMedianDenoise": (1, 0.5),
    "TestBilateralDenoise": (0.05, 2., 0.5),
    "TestUnsharpMask": (2., 1., 0.),
}
AUX = {"TestBackgroundExtraction": "background", "TestStarAlignment": "mask", "TestSigmaClippingStack": "rejection_map"}
BATCH = [name for name in DEFAULTS if not name.endswith("Stack")]
ALL = [*DEFAULTS, *(name + "Batch" for name in BATCH)]
