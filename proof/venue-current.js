(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.352a9d410e1a9ae7.js","sha256":"352a9d410e1a9ae712656e2710eb845d433039930a69b0d7d300c22c90772b1d","count":171});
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
