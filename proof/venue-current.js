(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.cc35e135e2748b74.js","sha256":"cc35e135e2748b74a70886cc77b67ace61b6c4f86583b87c5cafe3ed09ff182c","count":171});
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
