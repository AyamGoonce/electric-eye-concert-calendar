(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.e74c4b9c118ac99d.js","sha256":"e74c4b9c118ac99d80a5b161ae8cbbdf2c56441ff66c69c4188ccdba2754335a","count":178});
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
