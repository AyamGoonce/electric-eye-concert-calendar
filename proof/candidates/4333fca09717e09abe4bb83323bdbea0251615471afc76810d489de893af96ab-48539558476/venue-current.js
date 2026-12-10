(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.fe1a0e12f9f1f435.js","sha256":"fe1a0e12f9f1f4351e629dee18f913b7bfb1ee7ded9ef3bac55fa64460b96592","count":172});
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
