(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.f9c0a7d56f6ef50d.js","sha256":"f9c0a7d56f6ef50d3d0bef3cb1f3e18cfdd1c465a985ebbe4c959cddcdc03356","count":173});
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
