(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.888ec6dca9c85898.js","sha256":"888ec6dca9c85898cd8735ed77c7c779811690ad92bef3ffb91f204f1295b700","count":170});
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
