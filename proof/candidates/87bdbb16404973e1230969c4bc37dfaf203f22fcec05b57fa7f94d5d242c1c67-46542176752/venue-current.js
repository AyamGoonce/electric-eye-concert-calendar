(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.dda546d17d5172b8.js","sha256":"dda546d17d5172b8e4131bb77c470c93f57e731d3a01a6e2787f038fbd025225","count":177});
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
