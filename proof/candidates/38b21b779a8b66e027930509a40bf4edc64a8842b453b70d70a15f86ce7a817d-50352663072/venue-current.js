(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.cc5e4d9248ac3bdc.js","sha256":"cc5e4d9248ac3bdc68a69a163eef617a040d2273573ed2fa4497487b176a6687","count":171});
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
