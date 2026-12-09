(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.1d7091f77c5b9e62.js","sha256":"1d7091f77c5b9e6264eba439e40e734c41acce32e6478a87cd6d65f266faa083","count":172});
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
