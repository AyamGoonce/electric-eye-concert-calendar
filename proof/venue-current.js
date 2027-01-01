(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.1c7e34133a8b3d3a.js","sha256":"1c7e34133a8b3d3a276cc5e5d0c55e99a7e84d9e34b183d4c0a61fd344ef839d","count":173});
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
