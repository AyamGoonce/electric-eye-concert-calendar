(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.6009fb395c00aa4e.js","sha256":"6009fb395c00aa4edb66ce26639190e01c70331fe36a3d75b60eeb3182bf4fc0","count":173});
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
