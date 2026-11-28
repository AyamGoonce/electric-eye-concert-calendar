(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.74107ead80fa73a7.js","sha256":"74107ead80fa73a7b9f5da1a0f528fe7778fd29a1613fa621ac381be33bcb1e3","count":180});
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
