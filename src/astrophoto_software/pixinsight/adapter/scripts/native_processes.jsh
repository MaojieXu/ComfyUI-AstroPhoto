// Only explicitly registered processes and fields are accepted. No script evaluation.
function bindNativeProcess(request) {
   var nativeProcess;
   var allowedFields;
   switch (request.process) {
      case "BlurXTerminator":
         if (typeof BlurXTerminator === "undefined") throw new Error("BlurXTerminator is not installed");
         nativeProcess = new BlurXTerminator;
         allowedFields = ["correct_only","sharpen_stars","adjust_star_halos","nonstellar_diameter","auto_nonstellar_psf","sharpen_nonstellar","overlap"];
         break;
      case "StarXTerminator":
         if (typeof StarXTerminator === "undefined") throw new Error("StarXTerminator is not installed");
         nativeProcess = new StarXTerminator;
         allowedFields = ["unscreen","overlap","stars"];
         break;
      case "NoiseXTerminator":
         if (typeof NoiseXTerminator === "undefined") throw new Error("NoiseXTerminator is not installed");
         nativeProcess = new NoiseXTerminator;
         allowedFields = ["denoise","denoise_intensity","denoise_color","denoise_high_freq","denoise_low_freq","denoise_intensity_high_freq","denoise_intensity_low_freq","denoise_color_high_freq","denoise_color_low_freq","frequency_scale","iterations","overlap","enable_color_separation","enable_frequency_separation"];
         break;
      case "AutomaticBackgroundExtractor":
         nativeProcess = new AutomaticBackgroundExtractor;
         allowedFields = ["targetCorrection","polyDegree","boxSize","boxSeparation","tolerance","deviation","unbalance","minBoxFraction","useBrightnessLimits","minBackground","maxBackground","normalize","abeDownsample","replaceTarget","discardModel"];
         break;
      case "BackgroundNeutralization":
         nativeProcess = new BackgroundNeutralization;
         allowedFields = ["backgroundLow","backgroundHigh","mode","targetBackground"];
         break;
      case "ChannelCombination":
         nativeProcess = new ChannelCombination;
         allowedFields = ["colorSpace","inheritAstrometricSolution"];
         break;
      case "ChannelExtraction":
         nativeProcess = new ChannelExtraction;
         allowedFields = ["colorSpace","inheritAstrometricSolution"];
         break;
      case "ChannelMatch":
         nativeProcess = new ChannelMatch;
         allowedFields = ["channels"];
         break;
      case "ColorCalibration":
         nativeProcess = new ColorCalibration;
         allowedFields = ["whiteLow","whiteHigh","structureDetection","structureLayers","noiseLayers","manualWhiteBalance","manualRedFactor","manualGreenFactor","manualBlueFactor","backgroundLow","backgroundHigh"];
         break;
      case "ColorSaturation":
         nativeProcess = new ColorSaturation;
         allowedFields = ["hueShift","HS"];
         break;
      case "ConvertToGrayscale":
         nativeProcess = new ConvertToGrayscale;
         allowedFields = [];
         break;
      case "ConvertToRGBColor":
         nativeProcess = new ConvertToRGBColor;
         allowedFields = [];
         break;
      case "CurvesTransformation":
         nativeProcess = new CurvesTransformation;
         allowedFields = ["K","Kt"];
         break;
      case "NarrowbandNormalization":
         nativeProcess = new NarrowbandNormalization;
         allowedFields = ["palette","lightness","blendMode","haBlend","scnr","o3Boost","s2Boost","ShadowPointment","highlightReduction","brightness"];
         break;
      case "SCNR":
         nativeProcess = new SCNR;
         allowedFields = ["colorToRemove","amount","protectionMethod","preserveLightness"];
         break;
      case "Convolution":
         nativeProcess = new Convolution;
         allowedFields = ["sigma","shape","aspectRatio","rotationAngle"];
         break;
      case "Deconvolution":
         nativeProcess = new Deconvolution;
         allowedFields = ["algorithm","numberOfIterations","useRegularization","noiseModel","psfMode","psfSigma","psfShape","psfAspectRatio","psfRotationAngle","psfMotionLength","psfMotionRotationAngle","deringing","deringingDark","deringingBright","toLuminance"];
         break;
      case "GradientHDRCompression":
         nativeProcess = new GradientHDRCompression;
         allowedFields = ["logMaxGradient","logMinGradient","expGradient","bRescale01","bPreserveColor"];
         break;
      case "HDRMultiscaleTransform":
         nativeProcess = new HDRMultiscaleTransform;
         allowedFields = ["numberOfLayers","numberOfIterations","invertedIterations","overdrive","medianTransform","midtonesBalanceMode","midtonesBalance","toLightness","preserveHue","luminanceMask"];
         break;
      case "LarsonSekanina":
         nativeProcess = new LarsonSekanina;
         allowedFields = ["centerX","centerY","radiusIncrement","angleIncrement","amount","threshold","deringing","useLuminance","highPass"];
         break;
      case "LocalHistogramEqualization":
         nativeProcess = new LocalHistogramEqualization;
         allowedFields = ["radius","histogramBins","slopeLimit","amount","circularKernel"];
         break;
      case "MorphologicalTransformation":
         nativeProcess = new MorphologicalTransformation;
         allowedFields = ["operator","interlacingDistance","lowThreshold","highThreshold","numberOfIterations","amount","selectionPoint"];
         break;
      case "RestorationFilter":
         nativeProcess = new RestorationFilter;
         allowedFields = ["algorithm","K","gamma","amount","linear","psfMode","psfSigma","psfShape","psfAspectRatio","psfRotationAngle","psfMotionLength","psfMotionRotationAngle","deringing","deringingDark","deringingBright","toLuminance"];
         break;
      case "UnsharpMask":
         nativeProcess = new UnsharpMask;
         allowedFields = ["sigma","amount","useLuminance","linear","deringing","deringingDark","deringingBright","rangeLow","rangeHigh"];
         break;
      case "Crop":
         nativeProcess = new Crop;
         allowedFields = ["leftMargin","topMargin","rightMargin","bottomMargin","noGUIMessages"];
         break;
      case "FastRotation":
         nativeProcess = new FastRotation;
         allowedFields = ["mode","noGUIMessages"];
         break;
      case "IntegerResample":
         nativeProcess = new IntegerResample;
         allowedFields = ["zoomFactor","downsamplingMode","gammaCorrection","noGUIMessages"];
         break;
      case "LinearFit":
         nativeProcess = new LinearFit;
         allowedFields = ["rejectLow","rejectHigh"];
         break;
      case "Superbias":
         nativeProcess = new Superbias;
         allowedFields = ["columns","rows","medianTransform","excludeLargeScale","multiscaleLayers","trimmingFactor"];
         break;
      case "Binarize":
         nativeProcess = new Binarize;
         allowedFields = ["thresholdRK","thresholdG","thresholdB","isGlobal"];
         break;
      case "RangeSelection":
         nativeProcess = new RangeSelection;
         allowedFields = ["lowRange","highRange","fuzziness","smoothness","screening","invert","toLightness"];
         break;
      case "StarMask":
         nativeProcess = new StarMask;
         allowedFields = ["shadowsClipping","midtonesBalance","highlightsClipping","waveletLayers","structureContours","noiseThreshold","aggregateStructures","binarizeStructures","largeScaleGrowth","smallScaleGrowth","growthCompensation","smoothness","invert","truncation","limit"];
         break;
      case "ATrousWaveletTransform":
         nativeProcess = new ATrousWaveletTransform;
         allowedFields = ["layers"];
         break;
      case "ACDNR":
         nativeProcess = new ACDNR;
         allowedFields = ["applyToLightness","applyToChrominance","sigmaL","amountL","shapeL","iterationsL","starProtectionL","starThresholdL","useMaskL","sigmaC","amountC","shapeC","iterationsC","starProtectionC","starThresholdC","useMaskC"];
         break;
      case "GREYCstoration":
         nativeProcess = new GREYCstoration;
         allowedFields = ["amplitude","numberOfIterations","contourPreservation","anisotropy","noiseScale","geometryRegularity","fastApproximation","coupledChannels","interpolation"];
         break;
      case "MultiscaleLinearTransform":
         nativeProcess = new MultiscaleLinearTransform;
         allowedFields = ["layers"];
         break;
      case "MultiscaleMedianTransform":
         nativeProcess = new MultiscaleMedianTransform;
         allowedFields = ["layers"];
         break;
      case "TGVDenoise":
         nativeProcess = new TGVDenoise;
         allowedFields = ["rgbkMode","filterEnabledL","strengthL","edgeProtectionL","smoothnessL","maxIterationsL","convergenceEnabledL","convergenceLimitL","filterEnabledC","strengthC","edgeProtectionC","smoothnessC","maxIterationsC","convergenceEnabledC","convergenceLimitC"];
         break;
      case "Invert":
         nativeProcess = new Invert;
         allowedFields = [];
         break;
      case "NoiseGenerator":
         nativeProcess = new NoiseGenerator;
         allowedFields = ["amount","distribution","impulsionalNoiseProbability","preserveBrightness"];
         break;
      case "Rescale":
         nativeProcess = new Rescale;
         allowedFields = ["mode"];
         break;
      case "SimplexNoise":
         nativeProcess = new SimplexNoise;
         allowedFields = ["amount","scale","offsetX","offsetY","operator"];
         break;
      case "AdaptiveStretch":
         nativeProcess = new AdaptiveStretch;
         allowedFields = ["noiseThreshold","useProtection","protection","maxCurvePoints"];
         break;
      case "ArcsinhStretch":
         nativeProcess = new ArcsinhStretch;
         allowedFields = ["stretch","blackPoint","protectHighlights","useRGBWS"];
         break;
      case "AutoHistogram":
         nativeProcess = new AutoHistogram;
         allowedFields = ["clip","clipTogether","clipLowR","clipLowG","clipLowB","clipHighR","clipHighG","clipHighB","stretch","stretchTogether","stretchMethod","targetMedianR","targetMedianG","targetMedianB"];
         break;
      case "DigitalDevelopment":
         nativeProcess = new DigitalDevelopment;
         allowedFields = ["a","b","sigma","m0","m1","m2"];
         break;
      case "ExponentialTransformation":
         nativeProcess = new ExponentialTransformation;
         allowedFields = ["functionType","order","sigma","useLightnessMask"];
         break;
      case "GeneralizedHyperbolicStretch":
         nativeProcess = new GeneralizedHyperbolicStretch;
         allowedFields = ["stretchType","stretchChannel","inverse","stretchFactor","localIntensity","symmetryPoint","shadowProtection","highlightProtection","blackPoint","whitePoint","colourBlend","clipType","useRGBWorkingSpace"];
         break;
      case "HistogramTransformation":
         nativeProcess = new HistogramTransformation;
         allowedFields = ["H"];
         break;
      case "MaskedStretch":
         nativeProcess = new MaskedStretch;
         allowedFields = ["targetBackground","numberOfIterations","clippingFraction","backgroundLow","backgroundHigh"];
         break;
      case "Debayer":
         nativeProcess = new Debayer;
         allowedFields = ["cfaPattern","debayerMethod","fbddNoiseReduction","evaluateNoise","evaluateSignal","noGUIMessages"];
         break;
      case "SplitCFA":
         nativeProcess = new SplitCFA;
         allowedFields = [];
         break;
      case "MergeCFA":
         nativeProcess = new MergeCFA;
         allowedFields = [];
         break;
      case "StarAlignment":
         nativeProcess = new StarAlignment;
         allowedFields = ["sensitivity","structureLayers","noiseLayers","hotPixelFilterRadius","noiseReductionFilterRadius","pixelInterpolation","clampingThreshold","distortionCorrection","ransacTolerance","ransacMaxIterations","useTriangles","maxStars","referenceIsFile","generateDrizzleData","noGUIMessages"];
         break;
      case "ImageIntegration":
         nativeProcess = new ImageIntegration;
         allowedFields = ["combination","weightMode","normalization","rejection","rejectionNormalization","sigmaLow","sigmaHigh","minMaxLow","minMaxHigh","pcClipLow","pcClipHigh","linearFitLow","linearFitHigh","clipLow","clipHigh","rangeClipLow","rangeLow","rangeClipHigh","rangeHigh","generateRejectionMaps","useCache","noGUIMessages"];
         break;
      case "HDRComposition":
         nativeProcess = new HDRComposition;
         allowedFields = ["maskBinarizingThreshold","maskSmoothness","maskGrowth","replaceLargeScales","autoExposures","rejectBlack","outputMasks","generate64BitResult"];
         break;
      case "GradientMergeMosaic":
         nativeProcess = new GradientMergeMosaic;
         allowedFields = ["type","nShrinkCount","nFeatherRadius","blackPoint","generateMask"];
         break;
      case "GradientHDRComposition":
         nativeProcess = new GradientHDRComposition;
         allowedFields = ["dLogBias","bKeepLog","bNegativeBias","generateMask"];
         break;
      case "Resample":
         nativeProcess = new Resample;
         allowedFields = ["xSize","ySize","interpolation","clampingThreshold","smoothness","gammaCorrection","noGUIMessages","mode"];
         break;
      case "Rotation":
         nativeProcess = new Rotation;
         allowedFields = ["angle","optimizeFast","interpolation","clampingThreshold","smoothness","gammaCorrection","noGUIMessages"];
         break;
      case "DynamicCrop":
         nativeProcess = new DynamicCrop;
         allowedFields = ["centerX","centerY","width","height","angle","interpolation","clampingThreshold","smoothness","gammaCorrection","noGUIMessages"];
         break;
      case "DefectMap":
         nativeProcess = new DefectMap;
         allowedFields = ["operation","structure","isCFA"];
         break;
      case "AssistedColorCalibration":
         nativeProcess = new AssistedColorCalibration;
         allowedFields = ["redCorrectionFactor","GreenCorrectionFactor","BlueCorrectionFactor","HistogramShadows","HistogramHighlights","HistogramMidtones","SaturationBoost"];
         break;
      case "CosmeticCorrection":
         nativeProcess = new CosmeticCorrection;
         allowedFields = ["amount","cfa","hotAutoCheck","hotAutoValue","coldAutoCheck","coldAutoValue","useAutoDetect"];
         break;
      case "ImageCalibration":
         nativeProcess = new ImageCalibration;
         allowedFields = ["enableCFA","cfaPattern","optimizeDarks","darkOptimizationLow","darkOptimizationWindow","calibrateDark","calibrateFlat","separateCFAFlatScalingFactors","flatScaleClippingFactor","pedestal","outputPedestal","pedestalMode","evaluateNoise","evaluateSignal","onError","noGUIMessages"];
         break;
      case "LRGBCombination":
         nativeProcess = new LRGBCombination;
         allowedFields = ["mL", "mc", "clipHighlights", "noiseReduction",
                          "layersRemoved", "layersProtected", "inheritAstrometricSolution"];
         break;
      default:
         throw new Error("Unsupported PixInsight process");
   }
   allowedFields.forEach(function (fieldName) {
      if (!Object.prototype.hasOwnProperty.call(request.parameters, fieldName) || !(fieldName in nativeProcess))
         throw new Error("Unsupported native field: " + fieldName);
      nativeProcess[fieldName] = request.parameters[fieldName];
   });
   return nativeProcess;
}

function bindSourceViews(request, sourceWindows, nativeProcess) {
   if (request.process === "LRGBCombination")
      nativeProcess.channels = request.parameters.channels.map(function (channel) {
         return [channel[0], channel[0] ? sourceWindows[channel[1]].mainView.id : "", channel[2]];
      });
   if (request.process === "DefectMap")
      nativeProcess.mapId = sourceWindows.reference.mainView.id;
   if (request.calibration) {
      nativeProcess.targetFrames = [[true, request.calibration.image]];
      if (request.process === "ImageCalibration") {
         nativeProcess.outputDirectory = request.calibration.directory;
         nativeProcess.outputPostfix = "_calibrated";
         ["Bias", "Dark", "Flat"].forEach(function (masterName) {
            var masterPath = request.calibration[masterName.toLowerCase()];
            nativeProcess["master" + masterName + "Enabled"] = Boolean(masterPath);
            nativeProcess["master" + masterName + "Path"] = masterPath || "";
         });
      } else {
         nativeProcess.outputDir = request.calibration.directory;
         nativeProcess.postfix = "_calibrated";
      }
      nativeProcess.outputExtension = ".xisf";
   }
   if (request.sequence) {
      var frames = request.sequence.map(function (source) {
         return request.process === "ImageIntegration" ? [true, source.temporaryPath, "", ""] : [true, source.temporaryPath];
      });
      if (request.process === "ImageIntegration" || request.process === "HDRComposition")
         nativeProcess.images = frames;
      else
         nativeProcess.targetFrames = frames;
   }
   if (request.process === "MergeCFA")
      for (var planeIndex = 0; planeIndex < 4; ++planeIndex)
         nativeProcess["sourceCFAImage" + planeIndex] = sourceWindows["cfa" + planeIndex].mainView.id;
   if (request.process === "StarAlignment")
      nativeProcess.referenceImage = sourceWindows.reference.mainView.id;
   if (request.process === "ChannelExtraction")
      nativeProcess.channels = ["first", "second", "third"].map(function (portName) {
         return [true, "AstroPhoto_" + portName];
      });
   if (request.process === "ChannelCombination")
      nativeProcess.channels = ["first", "second", "third"].map(function (portName) {
         return [true, sourceWindows[portName].mainView.id];
      });
   if (request.process === "LinearFit")
      nativeProcess.referenceViewId = sourceWindows.reference.mainView.id;
}
