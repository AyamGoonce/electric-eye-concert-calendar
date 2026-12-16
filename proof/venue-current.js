(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.ff3c727ce6b67d9a.js","sha256":"ff3c727ce6b67d9a896213097b1578c73d390e7467429cd573bbe166ac2c0fca","count":171});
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
