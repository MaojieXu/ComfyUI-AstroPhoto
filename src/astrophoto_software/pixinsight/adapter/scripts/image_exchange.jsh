#include <pjsr/DataType.jsh>
#include <pjsr/UndoFlag.jsh>

// The SDK owns the NPY headers. PixInsight sees only Float32 sample blocks.
function openMonochromeSource(sourceLocation, imageLayout) {
   var sourceWindow = new ImageWindow(imageLayout.width, imageLayout.height, 1, 32, true, false);
   try {
      var sourceView = sourceWindow.mainView;
      var inputFile = new File();
      inputFile.openForReading(sourceLocation.path);
      try {
         inputFile.position = sourceLocation.offset;
         sourceView.beginProcess(UndoFlag_NoSwapFile);
         try {
            for (var topRow = 0; topRow < imageLayout.height; topRow += imageLayout.rows) {
               var bottomRow = Math.min(topRow + imageLayout.rows, imageLayout.height);
               var sampleCount = imageLayout.width * (bottomRow - topRow);
               var sampleBlock = inputFile.read(DataType_Float32Array, sampleCount);
               sourceView.image.setSamples(sampleBlock, new Rect(0, topRow, imageLayout.width, bottomRow), 0);
            }
         } finally {
            sourceView.endProcess();
         }
      } finally {
         inputFile.close();
      }
      return sourceWindow;
   } catch (readError) {
      sourceWindow.forceClose();
      throw readError;
   }
}

function writeRgbResult(resultWindow, imageLayout) {
   var resultImage = resultWindow.mainView.image;
   if (!resultImage.isColor || resultImage.numberOfChannels !== 3 ||
       resultImage.width !== imageLayout.width || resultImage.height !== imageLayout.height)
      throw new Error("Invalid RGB output geometry");

   var outputFile = new File();
   outputFile.openForReadWrite(imageLayout.output.path);
   try {
      outputFile.position = imageLayout.output.offset;
      var channelSamples = null;
      var interleavedSamples = null;
      for (var topRow = 0; topRow < imageLayout.height; topRow += imageLayout.rows) {
         var bottomRow = Math.min(topRow + imageLayout.rows, imageLayout.height);
         var blockBounds = new Rect(0, topRow, imageLayout.width, bottomRow);
         var sampleCount = imageLayout.width * (bottomRow - topRow);
         if (channelSamples === null || channelSamples.length !== sampleCount) {
            channelSamples = new Float32Array(sampleCount);
            interleavedSamples = new Float32Array(sampleCount * 3);
         }
         // PJSR exposes planes; the node cache is HWC with adjacent R, G, B samples.
         for (var channelIndex = 0; channelIndex < 3; ++channelIndex) {
            resultImage.getSamples(channelSamples, blockBounds, channelIndex);
            for (var sampleIndex = 0; sampleIndex < sampleCount; ++sampleIndex)
               interleavedSamples[3 * sampleIndex + channelIndex] = channelSamples[sampleIndex];
         }
         outputFile.write(interleavedSamples);
      }
   } finally {
      outputFile.close();
   }
}
