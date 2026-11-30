(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.84ccc56f894f43e3.js","sha256":"84ccc56f894f43e3bd62a2e1864b78805a7626c2d90578f82f0b04bb3e686008","count":177});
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
