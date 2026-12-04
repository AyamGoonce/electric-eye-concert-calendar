(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.a85c787b24bf9f8a.js","sha256":"a85c787b24bf9f8a25220eeddac47ad0cd598e57668dd47875e31d6adef13b5d","count":177});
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
