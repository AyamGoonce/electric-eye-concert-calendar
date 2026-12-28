(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.b31793e2b8d197ea.js","sha256":"b31793e2b8d197ea8826eb396e993a1cecd939c5b1779391cca5c7d8a7c6f199","count":170});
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
