(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.cc9f4b1381ef3702.js","sha256":"cc9f4b1381ef3702d7b613e0b704564e07b11b11291309dde68d4b3dd67bcb51","count":173});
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
