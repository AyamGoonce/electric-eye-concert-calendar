(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.d2534ffcd0c33c6e.js","sha256":"d2534ffcd0c33c6ed1d923f1b14d0a405052572fb436f1564a261ed4d38092a9","count":173});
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
