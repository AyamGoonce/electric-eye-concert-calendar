(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.3da5d6327834c01a.js","sha256":"3da5d6327834c01a88fa97fdd7d8610093b27f55504bdda57e91d7a857b1371c","count":174});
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
