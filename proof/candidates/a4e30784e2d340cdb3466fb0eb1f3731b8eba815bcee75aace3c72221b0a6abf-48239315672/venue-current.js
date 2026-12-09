(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.58cc2fed5f9bae08.js","sha256":"58cc2fed5f9bae083d1f5591b9d5a34254a932377134868b7e46a41856b2afbf","count":171});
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
