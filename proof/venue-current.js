(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.04b228bc4bb7b3de.js","sha256":"04b228bc4bb7b3ded7f02a4197f7ddd067860df6a6c4fbb7c49c57c7ceaea2e7","count":166});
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
