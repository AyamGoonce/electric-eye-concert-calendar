(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.89f3866eff466c2b.js","sha256":"89f3866eff466c2bed25a892ec91c8d7bf3dfc684b8b21eff78b4bbef4577c9b","count":177});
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
