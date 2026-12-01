(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.b0108d55e259c96e.js","sha256":"b0108d55e259c96e50a059b52c201f5d661fbd98d4e8e56c9a19e9386b04ef90","count":177});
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
