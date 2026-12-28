#include <pjsr/DataType.jsh>
#include <pjsr/UndoFlag.jsh>

// The SDK owns the NPY headers. PixInsight sees only Float32 sample blocks.
function openImageSource(sourceLocation, blockRows) {
   var channelCount = sourceLocation.channels;
   var sourceWindow = new ImageWindow(sourceLocation.width, sourceLocation.height, channelCount, 32, true, channelCount === 3);
   try {
      var sourceView = sourceWindow.mainView;
      var inputFile = new File();
      inputFile.openForReading(sourceLocation.path);
      try {
         inputFile.position = sourceLocation.offset;
         sourceView.beginProcess(UndoFlag_NoSwapFile);
         try {
            for (var topRow = 0; topRow < sourceLocation.height; topRow += blockRows) {
               var bottomRow = Math.min(topRow + blockRows, sourceLocation.height);
               var sampleCount = sourceLocation.width * (bottomRow - topRow);
               var sampleBlock = inputFile.read(DataType_Float32Array, sampleCount * channelCount);
               var bounds = new Rect(0, topRow, sourceLocation.width, bottomRow);
               if (channelCount === 1)
                  sourceView.image.setSamples(sampleBlock, bounds, 0);
               else {
                  var plane = new Float32Array(sampleCount);
                  for (var channel = 0; channel < channelCount; ++channel) {
                     for (var index = 0; index < sampleCount; ++index)
                        plane[index] = sampleBlock[index * channelCount + channel];
                     sourceView.image.setSamples(plane, bounds, channel);
                  }
               }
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

function writeImageResult(resultWindow, imageLayout) {
   var resultImage = resultWindow.mainView.image;
   if (imageLayout.geometryPath) {
      if (resultImage.width > imageLayout.width || resultImage.height > imageLayout.height)
         throw new Error("Result exceeds reserved dimensions");
      imageLayout.width = resultImage.width;
      imageLayout.height = resultImage.height;
      File.writeTextFile(imageLayout.geometryPath, JSON.stringify([resultImage.height, resultImage.width]));
   }
   if (resultImage.isColor !== (imageLayout.channels === 3) || resultImage.numberOfChannels !== imageLayout.channels ||
       resultImage.width !== imageLayout.width || resultImage.height !== imageLayout.height)
      throw new Error("Unexpected output geometry");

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
            if (imageLayout.channels === 3)
               interleavedSamples = new Float32Array(sampleCount * 3);
         }
         if (imageLayout.channels === 1) {
            resultImage.getSamples(channelSamples, blockBounds, 0);
            outputFile.write(channelSamples);
            continue;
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
