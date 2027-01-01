(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.dfe85530d62f8592.js","sha256":"dfe85530d62f859252ae614c5fcb561298e1dce2d792592f4d4a47cfaef68b0a","count":173});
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
