(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.263bdb75a2f7e30f.js","sha256":"263bdb75a2f7e30f1f2644da550a6560dbdf614d0426451c274cf4fa9b5c0ee7","count":166});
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
