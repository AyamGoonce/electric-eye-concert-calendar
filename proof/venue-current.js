(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.48152c2aac2d3052.js","sha256":"48152c2aac2d3052a03d21a39b46b1d32f49298580856b18f4cd10bc4f0579d4","count":167});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeVenueManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:venue-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:venue-data-error", {detail:{reason:"venue data unavailable"}}));
  };
  document.head.appendChild(script);
}());
