(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.5827d380e2aa4e27.js","sha256":"5827d380e2aa4e275af82cf32e6a3861d434ce0a7e4a4865fd9c9befedad3e3d","count":172});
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
