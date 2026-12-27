#include "image_exchange.jsh"

// This worker belongs to a single AstroPhoto-launched instance. No source
// pixels, active-view references or process objects survive between jobs.
var exchangeDirectory = File.extractDrive(#__FILE__) + File.extractDirectory(#__FILE__) + "/";

function publishReceipt(receiptName, receiptFields) {
   var receiptPath = exchangeDirectory + receiptName + ".json";
   receiptFields.pid = CoreApplication.pid;
   File.writeTextFile(receiptPath + ".pending", JSON.stringify(receiptFields));
   File.move(receiptPath + ".pending", receiptPath);
}

function executeNativeProcess(request, sourceWindows) {
   if (request.process !== "LRGBCombination")
      throw new Error("Unknown native process");

   var nativeProcess = new LRGBCombination;
   var parameters = request.parameters;
   nativeProcess.channels = parameters.channels.map(function (channel) {
      var sourceId = channel[0] ? sourceWindows[channel[1]].mainView.id : "";
      return [channel[0], sourceId, channel[2]];
   });
   var nativeFields = ["mL", "mc", "clipHighlights", "noiseReduction",
                       "layersRemoved", "layersProtected", "inheritAstrometricSolution"];
   nativeFields.forEach(function (fieldName) {
      nativeProcess[fieldName] = parameters[fieldName];
   });

   var previousViewIds = ImageWindow.windows.map(function (imageWindow) {
      return imageWindow.mainView.id;
   });
   if (nativeProcess.executeGlobal() === false)
      throw new Error("Native execution failed");

   var createdWindows = ImageWindow.windows.filter(function (imageWindow) {
      return previousViewIds.indexOf(imageWindow.mainView.id) < 0;
   });
   if (createdWindows.length !== 1)
      throw new Error("Expected one new result");
   return createdWindows[0];
}

function processImageRequest(request, progress) {
   var sourceWindows = {};
   var outputWindow = null;
   try {
      Object.keys(request.sources).forEach(function (portName) {
         progress.stage = "read " + portName;
         sourceWindows[portName] = openMonochromeSource(request.sources[portName], request);
      });
      progress.stage = "native execution";
      outputWindow = executeNativeProcess(request, sourceWindows);
      progress.stage = "write RGB";
      writeRgbResult(outputWindow, request);
      progress.stage = "close views";
   } finally {
      if (outputWindow !== null)
         outputWindow.forceClose();
      Object.keys(sourceWindows).forEach(function (portName) {
         sourceWindows[portName].forceClose();
      });
   }
}

function servePixInsightRequests() {
   // The adapter normally sends "stop". Allow extra time before orphan cleanup.
   var orphanGraceMilliseconds = 120000;
   var idleTimeoutMilliseconds = 0;
   publishReceipt("ready", {available: typeof LRGBCombination === "function"});
   for (var requestNumber = 1; ; ++requestNumber) {
      var requestPath = exchangeDirectory + "request-" + requestNumber + ".json";
      var idleDeadline = Date.now() + idleTimeoutMilliseconds + orphanGraceMilliseconds;
      while (!File.exists(requestPath)) {
         if (File.exists(exchangeDirectory + "stop") || Date.now() >= idleDeadline)
            return;
         processEvents();
         msleep(10);
      }
      var receiptName = "result-" + requestNumber;
      var progress = {stage: "request"};
      try {
         var request = JSON.parse(File.readTextFile(requestPath));
         if (String(request.pid) !== String(CoreApplication.pid) || request.number !== requestNumber)
            throw new Error("Request identity mismatch");
         idleTimeoutMilliseconds = request.idleTimeoutSeconds * 1000;
         processImageRequest(request, progress);
         publishReceipt(receiptName, {number: requestNumber, ok: true});
      } catch (processError) {
         console.criticalln(String(processError));
         publishReceipt(receiptName, {number: requestNumber, ok: false, stage: progress.stage,
                                      error: processError.name, line: processError.lineNumber});
         return;
      }
      if (typeof gc === "function")
         gc();
   }
}

servePixInsightRequests();
