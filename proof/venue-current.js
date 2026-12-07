(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.45bfa372ed9e4203.js","sha256":"45bfa372ed9e4203298ed3eb21c9cfa3bc2141ad2762d088ca8fbda3a4651efc","count":173});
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
