#include "image_exchange.jsh"
#include "native_processes.jsh"

// This worker belongs to a single AstroPhoto-launched instance. No source
// pixels, active-view references or process objects survive between jobs.
var exchangeDirectory = File.extractDrive(#__FILE__) + File.extractDirectory(#__FILE__) + "/";

function publishReceipt(receiptName, receiptFields) {
   var receiptPath = exchangeDirectory + receiptName + ".json";
   receiptFields.pid = CoreApplication.pid;
   File.writeTextFile(receiptPath + ".pending", JSON.stringify(receiptFields));
   File.move(receiptPath + ".pending", receiptPath);
}

function processImageRequest(request, progress) {
   var sourceWindows = {};
   var previousIds = ImageWindow.windows.map(function (imageWindow) { return imageWindow.mainView.id; });
   function createdWindows() {
      return ImageWindow.windows.filter(function (imageWindow) {
         return previousIds.indexOf(imageWindow.mainView.id) < 0;
      });
   }
   try {
      progress.stage = "bind " + request.process;
      var operation = bindNativeProcess(request);
      var stagedSources = request.calibration ? Object.keys(request.sources).map(function (portName) {
         var source = request.sources[portName];
         source.temporaryPath = request.calibration[portName];
         return source;
      }) : request.sequence;
      if (stagedSources)
         stagedSources.forEach(function (source, frameIndex) {
            progress.stage = "prepare frame " + frameIndex;
            var frameWindow = openImageSource(source, request.rows);
            try {
               if (!frameWindow.saveAs(source.temporaryPath, false, false, false, false))
                  throw new Error("Cannot stage sequence frame");
            } finally {
               frameWindow.forceClose();
            }
         });
      if (!request.calibration) Object.keys(request.sources).forEach(function (portName) {
         progress.stage = "read " + portName;
         sourceWindows[portName] = openImageSource(request.sources[portName], request.rows);
      });
      progress.stage = "native " + request.process;
      bindSourceViews(request, sourceWindows, operation);
      var targetWindow = sourceWindows.image;
      if (targetWindow && sourceWindows.mask) {
         targetWindow.mask = sourceWindows.mask;
         targetWindow.maskInverted = request.invertMask === true;
         targetWindow.maskEnabled = true;
      }
      var completed = targetWindow ? operation.executeOn(targetWindow.mainView, false) : operation.executeGlobal();
      if (completed === false)
         throw new Error("Native execution failed");
      if (request.calibration) {
         progress.stage = "open calibrated frame";
         var calibratedWindows = ImageWindow.open(request.calibration.directory + "/image_calibrated.xisf");
         if (calibratedWindows.length !== 1)
            throw new Error("Expected one calibrated frame");
      }
      var results = createdWindows().filter(function (imageWindow) {
         return !Object.keys(sourceWindows).some(function (portName) {
            return sourceWindows[portName].mainView.id === imageWindow.mainView.id;
         });
      });
      var outputViews = {};
      if (request.process === "ChannelExtraction" || request.process === "SplitCFA") {
         Object.keys(request.outputs).forEach(function (portName) {
            var viewId = request.process === "SplitCFA" ? operation["outputViewId" + portName.slice(-1)] : "AstroPhoto_" + portName;
            outputViews[portName] = results.filter(function (result) { return result.mainView.id === viewId; })[0];
         });
      } else if (request.process === "StarXTerminator") {
         if (!targetWindow || results.length !== 1)
            throw new Error("Expected the starless target and one star image");
         outputViews.starless = targetWindow;
         outputViews.stars = results[0];
      } else if (request.process === "AutomaticBackgroundExtractor") {
         outputViews.image = targetWindow;
         outputViews.model = results[0];
      } else {
         var createsResult = !targetWindow || ["StarMask", "RangeSelection", "Superbias", "Debayer", "StarAlignment"].indexOf(request.process) >= 0;
         outputViews.image = createsResult ? results[0] : targetWindow;
      }
      var outputPorts = Object.keys(request.outputs);
      var usesTarget = targetWindow && outputPorts.some(function (portName) { return outputViews[portName] === targetWindow; });
      if (results.length !== outputPorts.length - (usesTarget ? 1 : 0))
         throw new Error("Unexpected number of output views");
      var publishedIds = [];
      outputPorts.forEach(function (portName) {
         progress.stage = "write " + portName;
         var result = outputViews[portName];
         if (!result || publishedIds.indexOf(result.mainView.id) >= 0)
            throw new Error("Missing or duplicate output: " + portName);
         publishedIds.push(result.mainView.id);
         writeImageResult(result, request.outputs[portName]);
      });
      progress.stage = "close views";
   } finally {
      createdWindows().reverse().forEach(function (imageWindow) { imageWindow.forceClose(); });
   }
}

function servePixInsightRequests() {
   // The adapter normally sends "stop". Allow extra time before orphan cleanup.
   var orphanGraceMilliseconds = 120000;
   var idleTimeoutMilliseconds = 0;
   publishReceipt("ready", {available: typeof ImageWindow === "function"});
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
                                      error: processError.name, message: String(processError), line: processError.lineNumber});
         return;
      }
      if (typeof gc === "function")
         gc();
   }
}

servePixInsightRequests();
